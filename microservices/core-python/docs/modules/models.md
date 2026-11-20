# Models

| | |
|---|---|
| **Scope** | cell (installation-wide, like the gateway it describes) |
| **Language** | Python |
| **Database** | `models_db` |

## Purpose
The models employees may think with, and the providers behind them. The person adds providers and models from
the web app's Settings: Anthropic (API key or auth token), Azure AI Foundry, Azure OpenAI, and OpenAI or any
OpenAI-compatible endpoint.

## Owns
- `models`: each added model's name (what employees and runs use), provider kind, provider model or deployment,
  endpoint, API version, the last 4 characters of its key, who added it and when. Never a key or a token.

Keys and tokens live only in the Model Gateway (LiteLLM with `STORE_MODEL_IN_DB`), encrypted with
`LITELLM_SALT_KEY` in the gateway's own `litellm_db`. Built-in models come from the gateway's config file.

## API (gRPC, `contracts/proto/wfk/model_service/v1/models.proto`)
- `ListModels`: built-in models, then added ones
- `AddModel` (a person only): writes the gateway first (a stable id, so adding again replaces), then the row.
  `ALREADY_EXISTS` for a taken name, `INVALID_ARGUMENT` for a bad name, key or non-https endpoint, `UNAVAILABLE`
  when the gateway is down (nothing is stored)
- `RemoveModel` (a person only): refuses built-in models and models an employee still thinks with
  (`FAILED_PRECONDITION`, naming them); removes the row, then the gateway entry
- `TestModel` (a person only): one tiny call through the gateway, no retries, at most 15 seconds

## Depends on
- the Model Gateway's admin API (`/model/info`, `/model/new`, `/model/delete`, `/v1/chat/completions`)
- workforce (`GetOrgChart`): who still thinks with a model

workforce asks `ListModels` for the models an employee may request, and falls back to `WFK_ALLOWED_MODELS` only
when this module cannot be reached.

## Failure behaviour
The gateway is written before the catalog row, and adding again replaces the gateway entry, so a failure between
the two is repaired by trying again. A key is never logged, stored here or returned.

## Folder layout (inside core-python)
```
src/core_python/models/
  domain/catalog.py      what an entry must say per provider; the gateway's parameters
  adapters/gateway.py    LiteLLM admin API
  adapters/catalog.py    models_db
  api/models.py          ModelService
migrations/models/
```
