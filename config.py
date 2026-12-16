"""Application configuration loaded from environment variables and an optional .env file."""

import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAPI_SPEC_URL = (
    "https://backend.localwomenhandicrafts.com/api/schema/"
)
DEFAULT_API_BASE_URL = "https://backend.localwomenhandicrafts.com"


class MissingCredentialsError(ValueError):
    """Raised when required credentials are not configured."""


class Settings(BaseModel):
    """Validated model, API, JWT, Google authentication, and agent settings."""

    model_config = ConfigDict(str_strip_whitespace=True)

    model: str = Field(default=DEFAULT_MODEL, min_length=1)
    google_genai_use_vertexai: bool = False
    google_api_key: str = Field(default="", repr=False)
    google_cloud_project: str = ""
    google_cloud_location: str = "us-central1"
    openapi_spec_url: str = Field(default=DEFAULT_OPENAPI_SPEC_URL, min_length=1)
    api_base_url: str = Field(default=DEFAULT_API_BASE_URL, min_length=1)
    jwt_access_token: str = Field(default="", repr=False)
    agent_name: str = Field(default="assistant", min_length=1)
    agent_description: str = Field(
        default="General-purpose AI assistant", min_length=1
    )
    agent_instruction: str = Field(
        default="You are a helpful, accurate, and reliable AI assistant.",
        min_length=1,
    )

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        if any(character.isspace() for character in value) or "/" in value:
            raise ValueError("MODEL must be a Gemini model name without a prefix.")
        return value

    @field_validator("openapi_spec_url", "api_base_url")
    @classmethod
    def validate_https_url(cls, value: str) -> str:
        parsed_url = urlsplit(value)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError("API and OpenAPI URLs must use HTTPS.")
        return value

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> "Settings":
        """Create settings from an environment mapping without changing process env."""
        return cls(
            model=environment.get("MODEL", DEFAULT_MODEL),
            google_genai_use_vertexai=environment.get(
                "GOOGLE_GENAI_USE_VERTEXAI", "false"
            ),
            google_api_key=environment.get("GOOGLE_API_KEY", ""),
            google_cloud_project=environment.get("GOOGLE_CLOUD_PROJECT", ""),
            google_cloud_location=environment.get(
                "GOOGLE_CLOUD_LOCATION", "us-central1"
            ),
            openapi_spec_url=environment.get(
                "OPENAPI_SPEC_URL", DEFAULT_OPENAPI_SPEC_URL
            ),
            api_base_url=environment.get("API_BASE_URL", DEFAULT_API_BASE_URL),
            jwt_access_token=environment.get("JWT_ACCESS_TOKEN", ""),
            agent_name=environment.get("AGENT_NAME", "assistant"),
            agent_description=environment.get(
                "AGENT_DESCRIPTION", "General-purpose AI assistant"
            ),
            agent_instruction=environment.get(
                "AGENT_INSTRUCTION",
                "You are a helpful, accurate, and reliable AI assistant.",
            ),
        )


def load_settings() -> Settings:
    """Load project-local .env values without overriding existing environment values."""
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    return Settings.from_environment(os.environ)


def validate_api_credentials(settings: Settings) -> None:
    """Require the existing backend-issued access token without exposing it."""
    token = settings.jwt_access_token
    if not token or token.lower().startswith(
        ("your_", "replace_", "placeholder", "your-")
    ):
        raise MissingCredentialsError(
            "JWT_ACCESS_TOKEN must contain an existing backend-issued access token."
        )
