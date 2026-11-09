"""Unavailable model provider when no reaction model is configured."""

from app.schemas.reaction import (
    ReactionSubmissionRequest,
    ReactionResult,
    ProviderHealth,
)


class UnavailableReactionModelProvider:
    """Clear disabled state when no model API provider is configured."""

    async def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider="unavailable",
            status="unavailable",
            message="No reaction model provider configured. Set MODEL_PROVIDER=mock for development or configure MODEL_API_BASE_URL.",
        )

    async def predict_reaction(
        self, request: ReactionSubmissionRequest, job_id: str
    ) -> ReactionResult:
        raise RuntimeError(
            "Reaction Model is currently unavailable. No model API endpoint is configured and demo mode is disabled."
        )
