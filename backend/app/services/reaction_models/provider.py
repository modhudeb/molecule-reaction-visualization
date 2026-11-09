"""Reaction model provider interfaces and definitions."""

from typing import Protocol, runtime_checkable
from app.schemas.reaction import (
    ReactionSubmissionRequest,
    ReactionResult,
    ProviderHealth,
)


@runtime_checkable
class ReactionModelProvider(Protocol):
    """Protocol for reaction prediction/simulation providers."""

    async def predict_reaction(
        self, request: ReactionSubmissionRequest, job_id: str
    ) -> ReactionResult:
        """Run reaction simulation or prediction."""
        ...

    async def health(self) -> ProviderHealth:
        """Check provider health and readiness."""
        ...
