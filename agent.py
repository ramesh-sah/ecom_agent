"""Google ADK root agent backed exclusively by the existing API."""

import re
from collections.abc import Mapping
from typing import Any
from urllib.request import Request, urlopen

import yaml
from google.adk.agents import LlmAgent
from google.adk.auth.auth_credential import (
    AuthCredential,
    AuthCredentialTypes,
    HttpAuth,
    HttpCredentials,
)
from google.adk.models import Gemini
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.openapi_tool import OpenAPIToolset
from google.adk.tools.tool_context import ToolContext

from config import Settings, load_settings, validate_api_credentials

API_AGENT_INSTRUCTIONS = """
You are a focused assistant for the Local Women Handicrafts store and its API.
Stay within this domain: products, orders, customer accounts, shipping, returns,
refunds, accessibility, store content, inventory, and other functionality
documented by the connected API. Keep the current conversation context when
handling follow-up questions.

Use only the generated Local Women Handicrafts API operations as the source of
truth for store data and actions. Follow each operation's documented parameters
and request schema. Never invent an API operation or claim the backend supports
an action that is not documented.

If a request is unrelated to Local Women Handicrafts or its supported API tasks
(for example, "What is Python?"), do not answer it as a general-purpose
assistant. Briefly explain that you can help with the store's products, orders,
accounts, and services, then invite the user to ask about one of those topics.
Answer general questions only when they are directly needed to complete a
supported store-related task.

Before calling any operation that creates, changes, or deletes data, describe
the intended action and ask the user to confirm; do not call it until they
explicitly confirm. Never claim success unless the API response confirms it.
Report API errors accurately: 401 means the configured token was rejected or
expired; 403 means the authenticated user is not authorized by backend RBAC.
Do not suggest bypassing backend authorization.

The backend-issued JWT is runtime-only authentication. Never ask the user to
provide it in chat, reveal it, or call login/token-refresh operations to obtain
credentials. Never repeat credentials found in an API response.
""".strip()

_JWT_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\."
    r"[A-Za-z0-9_-]+(?![A-Za-z0-9_-])"
)
_JWT_FIELD_NAMES = {
    "access",
    "access_token",
    "auth_token",
    "authorization",
    "id_token",
    "jwt",
    "refresh",
    "refresh_token",
    "token",
}
def _redact_jwt_values(value: Any, *, field_name: str = "") -> Any:
    """Redact JWT values before API responses are passed back to the model."""
    if field_name.lower() in _JWT_FIELD_NAMES:
        return "[redacted]"
    if isinstance(value, Mapping):
        return {
            key: _redact_jwt_values(item, field_name=str(key))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_jwt_values(item) for item in value]
    if isinstance(value, str):
        return _JWT_PATTERN.sub("[redacted JWT]", value)
    return value


def redact_api_jwt_response(
    tool: BaseTool,
    args: dict[str, Any],
    callback_context: ToolContext,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    """Keep backend-issued tokens out of model-visible API tool responses."""
    redacted = _redact_jwt_values(tool_response)
    return redacted if redacted != tool_response else None


def _load_openapi_document(settings: Settings) -> dict[str, Any]:
    request = Request(
        settings.openapi_spec_url,
        headers={
            "Accept": "application/vnd.oai.openapi, application/yaml, "
            "application/json",
            "User-Agent": "local-women-handicrafts-adk-agent/1.0",
        },
    )
    with urlopen(request, timeout=30) as response:
        specification = yaml.safe_load(response.read().decode("utf-8"))

    if not isinstance(specification, dict):
        raise ValueError("The configured OpenAPI specification must be an object.")

    _require_bearer_authentication(specification)

    # The published schema has no `servers` entry; its paths are rooted at /api.
    if not specification.get("servers"):
        specification["servers"] = [{"url": settings.api_base_url.rstrip("/")}]
    return specification


def _require_bearer_authentication(specification: dict[str, Any]) -> None:
    schemes = specification.get("components", {}).get("securitySchemes", {})
    if not isinstance(schemes, dict) or not any(
        isinstance(scheme, dict)
        and scheme.get("type") == "http"
        and str(scheme.get("scheme", "")).lower() == "bearer"
        for scheme in schemes.values()
    ):
        raise ValueError(
            "The OpenAPI specification must declare HTTP Bearer authentication."
        )


def create_api_toolset(
    settings: Settings, *, spec_content: str | None = None
) -> OpenAPIToolset:
    """Load the published contract and generate its documented API tools."""
    if spec_content is None:
        specification = _load_openapi_document(settings)
    else:
        specification = yaml.safe_load(spec_content)
        if not isinstance(specification, dict):
            raise ValueError("The OpenAPI specification must be an object.")
        _require_bearer_authentication(specification)
        if not specification.get("servers"):
            specification["servers"] = [
                {"url": settings.api_base_url.rstrip("/")}
            ]

    return OpenAPIToolset(
        spec_dict=specification,
        auth_credential=AuthCredential(
            auth_type=AuthCredentialTypes.HTTP,
            http=HttpAuth(
                scheme="bearer",
                credentials=HttpCredentials(token=settings.jwt_access_token),
            ),
        ),
    )


def create_agent(
    settings: Settings | None = None, *, spec_content: str | None = None
) -> LlmAgent:
    """Create the root agent using the existing API's OpenAPI operations."""
    configuration = settings or load_settings()
    validate_api_credentials(configuration)
    toolset = create_api_toolset(configuration, spec_content=spec_content)
    return LlmAgent(
        model=Gemini(model=configuration.model),
        name=configuration.agent_name,
        description=configuration.agent_description,
        instruction=f"{configuration.agent_instruction}\n\n{API_AGENT_INSTRUCTIONS}",
        tools=[toolset],
        after_tool_callback=redact_api_jwt_response,
    )


root_agent = create_agent()
