"""Configuration for Walt.id API adapters, sourced from environment variables or .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class WaltidSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WALTID_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Service URLs
    wallet_url: str = Field("http://localhost:7001", description="Wallet API base URL")
    issuer_url: str = Field("http://localhost:7002", description="Issuer API base URL")
    verifier_url: str = Field("http://localhost:7003", description="Verifier API base URL")

    # OID4VCI / session URL prefixes as seen inside the docker network
    issuer_credential_issuer_url: str = Field(
        "http://waltid-issuer:7002/openid4vci",
        description="OID4VCI base URL as seen inside the docker network",
    )
    verifier_session_url: str = Field(
        "http://waltid-verifier:7003/verification-session",
        description="Verifier session URL prefix inside docker network",
    )

    # HTTP client tuning
    timeout: float = Field(30.0, description="HTTP timeout in seconds", ge=1.0)
    max_retries: int = Field(3, description="Max retry attempts on transient errors", ge=0)

    # Behaviour flags
    mock: bool = Field(False, description="Skip real API calls; return hardcoded values")


settings = WaltidSettings()
