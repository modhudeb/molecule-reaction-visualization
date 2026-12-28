"""HTTP Adapter Provider for connecting to the owner's future external ML reaction model."""

import asyncio
import datetime
from typing import Optional, Dict, Any
import httpx

from app.core.config import settings
from app.schemas.reaction import (
    ReactionSubmissionRequest,
    ReactionResult,
    ProviderHealth,
)

_client: Optional[httpx.AsyncClient] = None
_client_loop: Optional[asyncio.AbstractEventLoop] = None


def get_model_http_client() -> httpx.AsyncClient:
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
                read=float(settings.MODEL_API_TIMEOUT_SECONDS),
                write=10.0,
                pool=5.0,
            ),
        )
        _client_loop = loop
    return _client


async def close_model_http_client() -> None:
    """Gracefully close the shared model HTTP client if it belongs to the current loop."""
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


class HttpReactionModelProvider:
    """Configurable HTTP adapter that delegates reaction simulation to an external model API."""

    def __init__(self):
        self.base_url = settings.MODEL_API_BASE_URL.rstrip("/")
        self.predict_path = settings.MODEL_API_PREDICT_PATH
        self.health_path = settings.MODEL_API_HEALTH_PATH
        self.timeout = settings.MODEL_API_TIMEOUT_SECONDS
        self.headers = {}
        if settings.MODEL_API_KEY:
            self.headers[settings.MODEL_API_AUTH_HEADER] = (
                f"{settings.MODEL_API_AUTH_SCHEME} {settings.MODEL_API_KEY}".strip()
            )

    async def health(self) -> ProviderHealth:
        """Query the remote model API health endpoint."""
        url = f"{self.base_url}{self.health_path}"
        try:
            start_time = datetime.datetime.now()
            client = get_model_http_client()
            res = await client.get(url, headers=self.headers, timeout=5.0)
            latency = (datetime.datetime.now() - start_time).total_seconds() * 1000

            if res.status_code == 200:
                data: Dict[str, Any] = {}
                try:
                    parsed = res.json()
                    if isinstance(parsed, dict):
                        data = parsed
                except ValueError:
                    data = {}
                return ProviderHealth(
                    provider="http",
                    status="healthy",
                    modelName=data.get("model_name") or None,
                    version=data.get("version") or None,
                    latencyMs=round(latency, 2),
                    message="Connected to external reaction model service.",
                )
            else:
                return ProviderHealth(
                    provider="http",
                    status="degraded",
                    latencyMs=round(latency, 2),
                    message=f"Model API returned HTTP {res.status_code}.",
                )
        except Exception:
            return ProviderHealth(
                provider="http",
                status="unavailable",
                message="Cannot reach configured external model API.",
            )

    async def predict_reaction(
        self, request: ReactionSubmissionRequest, job_id: str
    ) -> ReactionResult:
        """Format request according to the external model API contract and call POST endpoint."""
        url = f"{self.base_url}/{self.predict_path.lstrip('/')}"

        # Construct payload matching Brain.md Section 6 schema
        payload = {
            "schema_version": "1.0",
            "job_id": job_id,
            "reactants": [
                {
                    "molecule_id": r.inputId,
                    "input_type": r.inputType,
                    "canonical_smiles": (
                        r.resolved.canonicalSmiles
                        if r.resolved and r.resolved.canonicalSmiles
                        else (r.inputValue if r.inputType == "smiles" else None)
                    ),
                    "input_value": r.inputValue,
                    "coefficient": r.coefficient,
                    "role": r.role,
                }
                for r in request.reactants
            ],
            "conditions": request.conditions.model_dump(),
            "requested_outputs": request.requestedOutputs,
        }

        try:
            client = get_model_http_client()
            res = await client.post(
                url,
                json=payload,
                headers=self.headers,
                timeout=httpx.Timeout(connect=5.0, read=float(self.timeout), write=10.0, pool=5.0),
            )
            if res.status_code != 200:
                raise RuntimeError(f"External model service returned HTTP {res.status_code}.")

            data = res.json()
            if not isinstance(data, dict):
                raise RuntimeError("External model service returned a non-object response.")
            return ReactionResult.model_validate(data)
        except httpx.TimeoutException as exc:
            raise TimeoutError(
                f"External model API timed out after {self.timeout} seconds."
            ) from exc
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError("Model prediction request failed.") from exc
