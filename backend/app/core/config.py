"""Application configuration."""

import json
from typing import Annotated, Any, List
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Molecular Reaction Workbench API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # CORS
    CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            raw = v.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of origin strings")
                items = parsed
            else:
                items = raw.split(",")
        elif isinstance(v, (list, tuple)):
            items = list(v)
        else:
            raise ValueError(
                "CORS_ORIGINS must be a list, tuple, JSON array string, or comma-separated string"
            )
        return [str(item).strip().rstrip("/") for item in items if str(item).strip()]

    # Model Provider Settings
    MODEL_PROVIDER: str = "mock"  # "mock", "http", or "unavailable"
    MODEL_API_BASE_URL: str = "http://localhost:8001"
    MODEL_API_KEY: str = ""
    MODEL_API_TIMEOUT_SECONDS: int = 120
    MODEL_API_HEALTH_PATH: str = "/health"
    MODEL_API_PREDICT_PATH: str = "/v1/predict-reaction"
    MODEL_API_AUTH_HEADER: str = "Authorization"
    MODEL_API_AUTH_SCHEME: str = "Bearer"

    # PubChem Lookup
    PUBCHEM_ENABLED: bool = True
    PUBCHEM_BASE_URL: str = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
    PUBCHEM_AUTOCOMPLETE_URL: str = "https://pubchem.ncbi.nlm.nih.gov/rest/autocomplete"
    PUBCHEM_TIMEOUT_SECONDS: int = 15
    PUBCHEM_MAX_RETRIES: int = 2
    PUBCHEM_MAX_RPS: float = 4.0
    PUBCHEM_USER_AGENT: str = "MolecularReactionWorkbench/1.0 (Scientific Research; Open Source)"

    # Crystal Structure Lookup (COD experimental CIF + Materials Project OPTIMADE)
    CRYSTAL_ENABLED: bool = True
    COD_BASE_URL: str = "https://www.crystallography.net/cod"
    OPTIMADE_MP_BASE_URL: str = "https://optimade.materialsproject.org/v1"
    CRYSTAL_TIMEOUT_SECONDS: int = 12

    # Open Babel Settings
    OPENBABEL_ENABLED: bool = True
    OPENBABEL_FORCEFIELD: str = "mmff94"  # "mmff94" or "uff"
    OPENBABEL_STEPS: int = 500

    # ASE Settings (Capability Gated)
    ASE_ENABLED: bool = True  # Enabled for supported EMT elements: Al, Cu, Ag, Au, Ni, Pd, Pt
    ASE_CALCULATOR: str = "emt"  # "emt" or "none"
    ASE_FMAX: float = 0.05
    ASE_MAX_STEPS: int = 60

    # AI Conformer Model Integration Boundary (Future Model)
    AI_CONFORMER_PROVIDER: str = "disabled"  # "disabled", "mock", or "http"
    AI_CONFORMER_MODEL_URL: str = ""
    AI_CONFORMER_MODEL_VERSION: str = "1.0.0"

    # Job Settings
    JOB_TIMEOUT_SECONDS: int = 300
    MOCK_JOB_DURATION_SECONDS: float = 1.2  # realistic async simulation feel

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
