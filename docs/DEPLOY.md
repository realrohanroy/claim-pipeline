# Running and deploying

The API is one container: FastAPI + LangGraph, with Tesseract installed for scanned pages.
It is stateless (no database, nothing written to disk), so any host that runs a Dockerfile works.

`POST /api/process` needs an API key (see below), so a public URL does not let strangers spend
your LLM credits. There is no per-key rate limit yet: a leaked key can still be used until you remove it.

## Configuration

All settings are environment variables; `.env.example` lists them. Two are required:

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `LLM_API_KEY` (or `OPENAI_API_KEY`) | yes | | Key for the OpenAI-compatible provider |
| `API_KEYS` | yes | | Comma-separated keys clients must send; without it the endpoint answers 503 |
| `AUTH_DISABLED` | no | | `true` runs with no key check; local development only |
| `LLM_MODEL` | no | `gpt-4o-mini` | Model for every call |
| `LLM_BASE_URL` | no | OpenAI | Another OpenAI-compatible provider |
| `MAX_UPLOAD_MB` | no | `20` | Larger uploads get 413 |
| `MAX_PAGES` | no | `100` | Longer PDFs get 413 |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` | no | off | Optional tracing; claim text is hidden from traces by default |
| `PORT` | no | `8000` | Set by Render and Railway |

Never bake keys into the image: `.dockerignore` excludes `.env`, and the hosts below inject variables at runtime.

## Locally with Docker

```
docker compose up --build
curl localhost:8000/ready
curl -H "X-API-Key: $API_KEY" -F claim_id=CLM-1 -F "file=@evals/golden/g011/document.pdf;type=application/pdf" localhost:8000/api/process
```

Compose reads `.env` if it exists, otherwise it passes the variables from your shell.

## Endpoints for the platform

- `GET /health`: liveness. Returns 200 while the process serves requests; makes no external calls. Use it as the platform health check.
- `GET /ready`: returns 503 unless Tesseract is found, an LLM key is set and API keys are configured. It does not call the LLM.

## API keys

Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and put it in `API_KEYS`.
Clients send it as `X-API-Key: <key>` or `Authorization: Bearer <key>`. A missing or wrong key gets 401;
the check runs before the upload is read. To rotate, add the new key next to the old one
(`API_KEYS=old,new`), move clients over, then remove the old one. Keys are never logged; each accepted
request logs a `key_id` (the first 8 hex characters of the key's SHA-256) so you can see which key was used.
- Every response carries `X-Request-ID`; send your own to correlate. Each JSON log line inside a request has the same `request_id`.

## Render

1. New **Web Service**, connect the repository, runtime **Docker** (Render detects the `Dockerfile`).
2. Under environment, add `LLM_API_KEY` and `API_KEYS` (and any optional variables above).
3. Set the health check path to `/health`.
4. Deploy. Render sets `PORT`; the container listens on it.

## Railway

1. New project from the GitHub repository. Railway builds the `Dockerfile` at the root.
2. Add `LLM_API_KEY` and `API_KEYS` under the service's variables.
3. Set the healthcheck path to `/health` in the service settings.
4. Generate a domain under networking to reach it.

## What has and has not been checked

Checked in this repo: the image builds, runs as a non-root user, passes its Docker health check,
returns `ready` with keys set, refuses `/api/process` without an API key, and processed two scanned golden PDFs (g011, g005) correctly through the container.
Not checked: an actual Render or Railway deploy, memory needs on a small instance, or the eval suite
inside the container (Debian's Tesseract version differs from the one the eval runs used).
