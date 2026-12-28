"""Shared, rate-limited, loop-aware HTTP client for PubChem PUG REST API."""

import asyncio
import logging
import random
import time
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_PERMANENT_STATUS_CODES = frozenset({200, 400, 404})

_client: Optional[httpx.AsyncClient] = None
_client_loop: Optional[asyncio.AbstractEventLoop] = None
_lock: Optional[asyncio.Lock] = None
_lock_loop: Optional[asyncio.AbstractEventLoop] = None
_next_slot: float = 0.0


class PubChemServiceError(RuntimeError):
    """Raised when PubChem is unavailable, throttled, or returns an unexpected error."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


def _get_rate_lock() -> asyncio.Lock:
    """Return an asyncio.Lock bound to the current running event loop."""
    global _lock, _lock_loop
    loop = asyncio.get_running_loop()
    if _lock is None or _lock_loop is not loop:
        _lock = asyncio.Lock()
        _lock_loop = loop
    return _lock


def get_pubchem_client() -> httpx.AsyncClient:
    """Return a shared httpx.AsyncClient bound to the current running event loop."""
    global _client, _client_loop
    loop = asyncio.get_running_loop()
    if _client is None or _client.is_closed or _client_loop is not loop:
        _client = httpx.AsyncClient(
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=10.0,
            ),
            timeout=httpx.Timeout(
                connect=5.0,
                read=float(settings.PUBCHEM_TIMEOUT_SECONDS),
                write=5.0,
                pool=5.0,
            ),
            headers={"User-Agent": settings.PUBCHEM_USER_AGENT},
        )
        _client_loop = loop
    return _client


async def close_pubchem_client() -> None:
    """Gracefully close the shared PubChem client if it belongs to the current loop."""
    global _client, _client_loop
    client = _client
    client_loop = _client_loop
    _client = None
    _client_loop = None
    if client is None or client.is_closed:
        return
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if client_loop is current_loop:
        await client.aclose()


async def _wait_for_rate_limit() -> None:
    """Reserve a rate-limit slot inside the lock and sleep outside the lock."""
    global _next_slot
    min_interval = 1.0 / max(0.5, min(settings.PUBCHEM_MAX_RPS, 4.0))
    lock = _get_rate_lock()
    async with lock:
        now = time.monotonic()
        if _next_slot <= now:
            _next_slot = now + min_interval
            wait = 0.0
        else:
            wait = _next_slot - now
            _next_slot = _next_slot + min_interval
    if wait > 0.0:
        await asyncio.sleep(wait)


async def _apply_throttling_control(header_value: Optional[str]) -> None:
    """Back off dynamically according to PubChem's X-Throttling-Control header."""
    if not header_value:
        return
    lower = header_value.lower()
    penalty = 0.0
    if "black" in lower:
        penalty = 2.0
        logger.warning("PubChem X-Throttling-Control reported BLACK status: %s", header_value)
    elif "red" in lower:
        penalty = 1.0
    elif "yellow" in lower:
        penalty = 0.5

    if penalty > 0.0:
        global _next_slot
        lock = _get_rate_lock()
        async with lock:
            target = time.monotonic() + penalty
            if target > _next_slot:
                _next_slot = target


def _compute_retry_delay(attempt: int, retry_after_header: Optional[str] = None) -> float:
    """Honor numeric Retry-After (capped at 5s) or use capped exponential backoff with jitter."""
    if retry_after_header:
        try:
            numeric = float(retry_after_header.strip())
            if numeric >= 0:
                return min(numeric, 5.0)
        except ValueError:
            pass
    return min(0.5 * (2 ** attempt) + random.uniform(0.0, 0.25), 4.0)


async def pubchem_request(
    method: str,
    path: str,
    *,
    base_url: Optional[str] = None,
    params: Optional[Dict[str, Any]] = None,
    data: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
    max_retries: Optional[int] = None,
) -> httpx.Response:
    """Issue a rate-limited PubChem PUG REST request with selective retries."""
    base = (base_url or settings.PUBCHEM_BASE_URL).rstrip("/")
    url = f"{base}/{path.lstrip('/')}"
    retries = settings.PUBCHEM_MAX_RETRIES if max_retries is None else max(0, int(max_retries))
    req_timeout = (
        httpx.Timeout(
            connect=min(5.0, float(timeout)),
            read=float(timeout),
            write=5.0,
            pool=5.0,
        )
        if timeout is not None
        else None
    )

    last_status: Optional[int] = None
    last_error: Optional[str] = None

    for attempt in range(retries + 1):
        await _wait_for_rate_limit()
        client = get_pubchem_client()
        try:
            kwargs: Dict[str, Any] = {}
            if params is not None:
                kwargs["params"] = params
            if data is not None:
                kwargs["data"] = data
            if req_timeout is not None:
                kwargs["timeout"] = req_timeout

            resp = await client.request(method.upper(), url, **kwargs)
            await _apply_throttling_control(resp.headers.get("X-Throttling-Control"))

            if resp.status_code in _PERMANENT_STATUS_CODES:
                return resp

            if resp.status_code in _RETRYABLE_STATUS_CODES:
                last_status = resp.status_code
                last_error = f"PubChem returned HTTP {resp.status_code}"
                if attempt < retries:
                    delay = _compute_retry_delay(attempt, resp.headers.get("Retry-After"))
                    logger.warning(
                        "PubChem %s %s returned %s; retrying in %.2fs (attempt %d/%d)",
                        method.upper(),
                        path,
                        resp.status_code,
                        delay,
                        attempt + 1,
                        retries,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise PubChemServiceError(
                    f"{last_error} after {retries + 1} attempt(s).",
                    status_code=last_status,
                )

            raise PubChemServiceError(
                f"Unexpected PubChem HTTP status {resp.status_code}.",
                status_code=resp.status_code,
            )

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            last_status = None
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                delay = _compute_retry_delay(attempt)
                logger.warning(
                    "PubChem %s %s failed (%s); retrying in %.2fs (attempt %d/%d)",
                    method.upper(),
                    path,
                    last_error,
                    delay,
                    attempt + 1,
                    retries,
                )
                await asyncio.sleep(delay)
                continue
            raise PubChemServiceError(
                f"PubChem request failed after {retries + 1} attempt(s): {last_error}",
                status_code=None,
            ) from exc

    raise PubChemServiceError(
        last_error or "PubChem request failed.",
        status_code=last_status,
    )
