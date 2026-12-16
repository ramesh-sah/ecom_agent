# Google ADK Agent: Local Women Handicrafts

A Python 3.12+ Google Agent Development Kit agent that uses the existing Local
Women Handicrafts backend as its only business API. `OpenAPIToolset` loads the
live OpenAPI document configured by the Swagger UI and generates tools for its
documented operations. The backend remains responsible for authentication,
authorization, business logic, and data.

The agent stays focused on store-related requests and redirects unrelated
questions rather than acting as a general-purpose assistant.

The Swagger UI at
<https://backend.localwomenhandicrafts.com/api/docs/> loads
<https://backend.localwomenhandicrafts.com/api/schema/>. The published schema
currently contains 294 operations and declares `jwtAuth` as HTTP Bearer/JWT. It
does not define an OpenAPI `servers` URL, so `API_BASE_URL` supplies the API
origin without changing the documented paths or operations.

## Installation

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Keep the existing `MODEL`, Google authentication mode, and Google credentials
configured as before. Set `JWT_ACCESS_TOKEN` in `.env` to an existing
backend-issued access token. The token is sent by ADK as
`Authorization: Bearer <JWT>` and is not included in prompts or logs. Never
commit `.env` or paste a real token into source control.

Change the token by replacing `JWT_ACCESS_TOKEN` in `.env` (or in the trusted
runtime environment), then restart the agent. This project does not issue or
refresh tokens and does not add a login system.

## Configuration

| Variable | Purpose |
| --- | --- |
| `OPENAPI_SPEC_URL` | OpenAPI YAML/JSON URL configured by the Swagger UI |
| `API_BASE_URL` | API origin; needed because the published schema has no `servers` entry |
| `JWT_ACCESS_TOKEN` | Existing backend-issued JWT access token |
| `AGENT_NAME` | ADK root agent name |
| `AGENT_DESCRIPTION` | ADK root agent description |
| `AGENT_INSTRUCTION` | Additional base instruction; API safety requirements are appended |
| `MODEL` | Gemini model; existing configuration is preserved |

Both URLs must use HTTPS. The schema's paths, HTTP methods, parameters,
request/response schemas, descriptions, and tags are consumed directly from the
backend document.

## Run

With `.env` configured:

```powershell
adk web . --host 127.0.0.1 --port 8080 --session_service_uri=memory://
```

## Docker

Create `.env` from `.env.example`, configure the existing Google model
credentials and backend JWT, then run:

```powershell
docker compose -f docker-compose.yml up --build
```

Open <http://localhost:8080>. Compose binds the ADK Web UI to localhost only;
ADK Web is unauthenticated and should not be exposed to an untrusted network.
The host `.env` is injected at runtime and excluded from the Docker build
context and image. Stop the service with:

```powershell
docker compose -f docker-compose.yml down
```

The agent asks for confirmation before write or delete operations. It reports
401 responses as authentication failures and 403 responses as backend
authorization/RBAC denials; it does not claim success without an API-confirmed
response. JWT-like values in API responses are redacted before those responses
are passed back to the model. ADK exposes the generated operations as individual
tools named from their OpenAPI operation IDs; this OpenAPIToolset version does
not provide tag-based tool grouping.

## Validation and tests

Run the local tests without making API mutations or calling a paid model:

```powershell
python -m pytest
```

The tests cover generated operations from an OpenAPI fixture, Bearer header
construction, missing-token handling, and response redaction. Automated tests
do not make API requests. For live validation, check a protected read operation
with a valid token, repeat with an invalid/expired token (expect 401), and use a
valid restricted-role account to confirm backend RBAC returns 403 where
appropriate.

The existing Google model/authentication configuration remains unchanged. The
example file uses Google AI Studio; Vertex AI can be selected using the
documented `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, and
`GOOGLE_CLOUD_LOCATION` settings already present in `.env.example`.
