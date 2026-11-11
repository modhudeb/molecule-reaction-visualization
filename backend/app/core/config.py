"""Application configuration."""

from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Molecular Reaction Workbench API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:4173",
    ]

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
    PUBCHEM_TIMEOUT_SECONDS: int = 15
    PUBCHEM_MAX_RETRIES: int = 2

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
