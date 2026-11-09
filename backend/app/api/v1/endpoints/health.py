"""Health and capabilities endpoints."""

from fastapi import APIRouter
from app.core.config import settings
from app.schemas.reaction import ProviderHealth, CapabilitiesResponse
from app.services.reaction_models import get_reaction_model_provider

router = APIRouter()


@router.get("/health")
async def get_health():
    """System health status."""
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
    }


@router.get("/capabilities", response_model=CapabilitiesResponse)
async def get_capabilities():
    """Expose application capabilities and configured providers."""
    provider = get_reaction_model_provider()
    p_health = await provider.health()

    return CapabilitiesResponse(
        version=settings.VERSION,
        modelProvider=settings.MODEL_PROVIDER,
        modelProviderStatus=p_health.status,
        features={
            "conformerGeneration3D": True,
            "pubchemLookup": settings.PUBCHEM_ENABLED,
            "realtimeSSE": True,
            "trajectoryPlayback": True,
            "illustrativeStages": True,
            "sketcherIntegration": True,
            "structureExport": True,
        },
        supportedFormats=["json-atoms-bonds", "sdf", "mol", "xyz"],
        demoReactionsAvailable=[
            "Diels-Alder [4+2] Cycloaddition",
            "Fischer Esterification",
            "SN2 Nucleophilic Substitution",
        ],
    )


@router.get("/providers/model/health", response_model=ProviderHealth)
async def get_model_provider_health():
    """Retrieve health of configured model provider."""
    provider = get_reaction_model_provider()
    return await provider.health()
