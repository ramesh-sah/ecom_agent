import asyncio
import io
import os
from unittest.mock import patch

import pytest
from google.adk.auth.auth_credential import AuthCredentialTypes
from google.adk.models import Gemini
from google.adk.tools.openapi_tool import OpenAPIToolset

from config import (
    DEFAULT_MODEL,
    DEFAULT_OPENAPI_SPEC_URL,
    MissingCredentialsError,
    Settings,
    validate_api_credentials,
)

TEST_SPEC = """\
openapi: 3.0.3
info:
  title: Local Women Handicrafts API
  version: 1.0.0
paths:
  /api/catalog/:
    get:
      operationId: catalog_list
      tags:
        - catalog
      security:
        - jwtAuth: []
      responses:
        '200':
          description: Catalog
    post:
      operationId: catalog_create
      tags:
        - catalog
      security:
        - jwtAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                name:
                  type: string
      responses:
        '201':
          description: Created
components:
  securitySchemes:
    jwtAuth:
      type: http
      scheme: bearer
      bearerFormat: JWT
"""

os.environ.setdefault("JWT_ACCESS_TOKEN", "test-backend-access-token")
with patch(
    "urllib.request.urlopen",
    return_value=io.BytesIO(TEST_SPEC.encode("utf-8")),
):
    from agent import (
        create_agent,
        create_api_toolset,
        redact_api_jwt_response,
        root_agent,
    )


def test_default_model_configuration_is_preserved() -> None:
    settings = Settings.from_environment({})

    assert settings.model == DEFAULT_MODEL == "gemini-3.5-flash-lite"
    assert settings.openapi_spec_url == DEFAULT_OPENAPI_SPEC_URL
    assert isinstance(root_agent.model, Gemini)
    assert root_agent.model.model == DEFAULT_MODEL


def test_toolset_generates_all_fixture_operations_with_bearer_auth() -> None:
    settings = Settings.from_environment(
        {"JWT_ACCESS_TOKEN": "test-backend-access-token"}
    )
    toolset = create_api_toolset(settings, spec_content=TEST_SPEC)

    assert isinstance(toolset, OpenAPIToolset)
    tools = asyncio.run(toolset.get_tools())
    assert {tool.name for tool in tools} == {"catalog_list", "catalog_create"}
    assert all(tool.endpoint.base_url == settings.api_base_url for tool in tools)
    assert all(tool.auth_scheme.scheme == "bearer" for tool in tools)
    assert all(
        tool.auth_credential.auth_type == AuthCredentialTypes.HTTP
        and tool.auth_credential.http.credentials.token
        == "test-backend-access-token"
        for tool in tools
    )

    catalog_tool = next(tool for tool in tools if tool.name == "catalog_list")
    auth_parameter, auth_arguments = catalog_tool._prepare_auth_request_params(
        catalog_tool.auth_scheme, catalog_tool.auth_credential
    )
    request_parameters = catalog_tool._prepare_request_params(
        [auth_parameter], auth_arguments
    )
    assert request_parameters["headers"]["Authorization"] == (
        "Bearer test-backend-access-token"
    )


def test_agent_registers_only_openapi_tools_and_confirmation_instructions() -> None:
    settings = Settings.from_environment(
        {"JWT_ACCESS_TOKEN": "test-backend-access-token"}
    )
    agent = create_agent(settings, spec_content=TEST_SPEC)

    assert len(agent.tools) == 1
    assert isinstance(agent.tools[0], OpenAPIToolset)
    assert "ask the user to confirm" in agent.instruction
    assert "Never claim success" in agent.instruction
    assert "401" in agent.instruction and "403" in agent.instruction
    instruction = " ".join(agent.instruction.split())
    assert "do not answer it as a general-purpose assistant" in instruction
    assert '"What is Python?"' in instruction


def test_jwt_credentials_are_redacted_from_api_responses() -> None:
    response = {
        "access": "eyJhbGci.eyJzdWI.signature",
        "details": ["received eyJhbGci.eyJzdWI.signature"],
        "user": {"email": "maker@example.test"},
    }

    result = redact_api_jwt_response(None, {}, None, response)  # type: ignore[arg-type]

    assert result == {
        "access": "[redacted]",
        "details": ["received [redacted JWT]"],
        "user": {"email": "maker@example.test"},
    }
    assert response["access"] == "eyJhbGci.eyJzdWI.signature"


def test_api_token_is_required_and_redacted_from_settings_repr() -> None:
    settings = Settings.from_environment({})

    with pytest.raises(MissingCredentialsError, match="JWT_ACCESS_TOKEN"):
        validate_api_credentials(settings)

    configured = Settings.from_environment(
        {"JWT_ACCESS_TOKEN": "test-backend-access-token"}
    )
    assert "test-backend-access-token" not in repr(configured)


def test_api_urls_require_https() -> None:
    with pytest.raises(ValueError, match="must use HTTPS"):
        Settings.from_environment({"API_BASE_URL": "http://example.test"})
