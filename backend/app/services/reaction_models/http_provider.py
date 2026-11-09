"""HTTP Adapter Provider for connecting to the owner's future external ML reaction model."""

import datetime
from typing import Optional, Dict, Any
import httpx

from app.core.config import settings
from app.schemas.reaction import (
    ReactionSubmissionRequest,
    ReactionResult,
    ProviderHealth,
)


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
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.get(url, headers=self.headers)
                latency = (datetime.datetime.now() - start_time).total_seconds() * 1000

                if res.status_code == 200:
                    data = res.json()
                    return ProviderHealth(
                        provider="http",
                        status="healthy",
                        modelName=data.get("model_name", "External-ML-Model"),
                        version=data.get("version", "1.0.0"),
                        latencyMs=round(latency, 2),
                        message="Connected to external reaction model service.",
                    )
                else:
                    return ProviderHealth(
                        provider="http",
                        status="degraded",
                        latencyMs=round(latency, 2),
                        message=f"Model API returned HTTP {res.status_code}: {res.text[:120]}",
                    )
        except Exception as exc:
            return ProviderHealth(
                provider="http",
                status="unavailable",
                message=f"Cannot reach model API at {url}: {str(exc)}",
            )

    async def predict_reaction(
        self, request: ReactionSubmissionRequest, job_id: str
    ) -> ReactionResult:
        """Format request according to the external model API contract and call POST endpoint."""
        url = f"{self.base_url}{self.predict_path}"

        # Construct payload matching Brain.md Section 6 schema
        payload = {
            "schema_version": "1.0",
            "job_id": job_id,
            "reactants": [
                {
                    "molecule_id": r.inputId,
                    "canonical_smiles": (
                        r.resolved.canonicalSmiles
                        if r.resolved and r.resolved.canonicalSmiles
                        else r.inputValue
                    ),
                    "coefficient": r.coefficient,
                    "role": r.role,
                }
                for r in request.reactants
            ],
            "conditions": request.conditions.model_dump(),
            "requested_outputs": request.requestedOutputs,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload, headers=self.headers)
                if res.status_code != 200:
                    raise RuntimeError(
                        f"External model service failed with status {res.status_code}: {res.text}"
                    )

                data = res.json()
                # Parse external response into ReactionResult schema
                return ReactionResult.model_validate(data)
        except httpx.TimeoutException:
            raise TimeoutError(
                f"External model API timed out after {self.timeout} seconds."
            )
        except Exception as exc:
            raise RuntimeError(f"Model prediction request failed: {str(exc)}")
