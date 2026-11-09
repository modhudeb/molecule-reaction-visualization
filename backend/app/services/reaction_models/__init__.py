"""Model provider registry and factory."""

from app.core.config import settings
from .provider import ReactionModelProvider
from .mock_provider import MockReactionModelProvider
from .http_provider import HttpReactionModelProvider
from .unavailable_provider import UnavailableReactionModelProvider


def get_reaction_model_provider() -> ReactionModelProvider:
    """Return the configured reaction model provider instance."""
    provider_name = settings.MODEL_PROVIDER.lower().strip()
    if provider_name == "mock":
        return MockReactionModelProvider()
    elif provider_name == "http":
        return HttpReactionModelProvider()
    else:
        return UnavailableReactionModelProvider()
