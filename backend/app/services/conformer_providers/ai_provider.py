"""AI Conformer Provider Protocol & Interface Boundary.

Placeholder / architecture boundary for a future machine-learning conformer prediction model (e.g. Uni-Mol, GeoMol, Equiformer).
Scientific honesty: Does not invent fake predictions. Returns method_unavailable until a model server is configured.
"""

from typing import Optional
from app.core.config import settings
from app.schemas.molecular import ConformerRequest
from app.services.conformer_providers.base import ConformerResult


class AIConformerProvider:
    name: str = "ai_conformer"

    def __init__(self):
        self.mode = settings.AI_CONFORMER_PROVIDER
        self.model_url = settings.AI_CONFORMER_MODEL_URL
        self.model_version = settings.AI_CONFORMER_MODEL_VERSION

    async def is_available(self) -> bool:
        return self.mode in ("mock", "http") and (self.mode == "mock" or bool(self.model_url))

    async def can_handle(self, request: ConformerRequest) -> bool:
        if not await self.is_available():
            return False
        return bool(request.smiles or request.formula)

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not await self.is_available():
            return ConformerResult(
                success=False,
                provider=self.name,
                method="AI Conformer Model",
                error="AI conformer prediction provider is disabled. Configure AI_CONFORMER_PROVIDER and AI_CONFORMER_MODEL_URL.",
            )

        # Future integration point for HTTP adapter or ML model inference
        return ConformerResult(
            success=False,
            provider=self.name,
            method="AI Conformer Model",
            error="AI conformer provider placeholder active. Connect validated model weights to enable.",
        )
