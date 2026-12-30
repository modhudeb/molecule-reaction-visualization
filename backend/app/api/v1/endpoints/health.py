"""Health and capabilities endpoints."""

from fastapi import APIRouter
from app.core.config import settings
from app.schemas.reaction import ProviderHealth, CapabilitiesResponse
from app.services.chemistry.standardizer import DIMORPHITE_AVAILABLE
from app.services.conformer_providers.registry import conformer_registry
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
    """Expose actual runtime application capabilities and configured providers."""
    provider = get_reaction_model_provider()
    p_health = await provider.health()
    caps = await conformer_registry.get_capabilities()

    any_3d = any(
        caps.get(k, {}).get("available", False)
        for k in ("pubchem3d", "crystal", "rdkit", "openbabel", "ase")
    )

    return CapabilitiesResponse(
        version=settings.VERSION,
        modelProvider=settings.MODEL_PROVIDER,
        modelProviderStatus=p_health.status,
        features={
            "conformerGeneration3D": any_3d,
            "pubchemLookup": caps.get("pubchem3d", {}).get("available", False),
            "crystalLookup": caps.get("crystal", {}).get("available", False),
            "openbabel": caps.get("openbabel", {}).get("available", False),
            "ase": caps.get("ase", {}).get("available", False),
            "tautomerCanonicalization": True,
            "phProtonation": DIMORPHITE_AVAILABLE,
            "realtimeSSE": p_health.status != "unavailable",
            "trajectoryPlayback": p_health.status != "unavailable",
            "illustrativeStages": settings.MODEL_PROVIDER == "mock",
            "sketcherIntegration": True,
            "structureExport": True,
        },
        supportedFormats=["json-atoms-bonds", "sdf", "mol", "xyz"],
        demoReactionsAvailable=(
            [
                "Diels-Alder [4+2] Cycloaddition",
                "Fischer Esterification",
                "SN2 Nucleophilic Substitution",
            ]
            if settings.MODEL_PROVIDER == "mock"
            else []
        ),
    )


@router.get("/providers/model/health", response_model=ProviderHealth)
async def get_model_provider_health():
    """Retrieve health of configured model provider."""
    provider = get_reaction_model_provider()
    return await provider.health()
