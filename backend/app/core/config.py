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
    PUBCHEM_TIMEOUT_SECONDS: int = 10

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
