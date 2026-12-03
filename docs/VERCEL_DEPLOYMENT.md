# Vercel multi-service deployment

SONIQ AI is configured as one Vercel deployment with three independently built
services:

| Service | Root | Public route | Purpose |
| --- | --- | --- | --- |
| web | `apps/web` | `/` | Next.js studio |
| api | repository root (`.`) | `/api/*` | Containerized FastAPI backend |
| mcp | `services/mcp` | `/mcp` | FastMCP Streamable HTTP endpoint |

## Routing and service communication

- The web client uses the same-origin `/api` path by default. This avoids a
  deployment-specific API hostname and works for preview deployments.
- Vercel forwards `/api/*` to the API service. The API service-scoped rewrite
  removes the `/api` prefix, so existing FastAPI routes such as `/v1/projects`
  remain unchanged.
- The MCP service consumes the API's internal URL through the
  `SONIQ_API_URL` service binding. Do not create a Vercel environment variable
  with that name; Vercel injects it for the binding.
- The MCP endpoint is public at `/mcp` for remote MCP clients and protected by
  Bearer-token authentication. The API is also public because the browser client
  calls it through `/api`; its data routes require the application API key.

## Required Vercel configuration

Configure these secrets/environment variables for Preview and Production:

- `DATABASE_URL`: externally hosted PostgreSQL connection string.
- `REDIS_URL`: externally hosted Redis connection string reachable by the API
  and both worker deployments.
- `API_KEY`: long random application API key.
- `SONIQ_MCP_TOKEN`: set to the same secret as `API_KEY`. The public MCP endpoint
  requires this Bearer token, then uses it when calling the protected API.
- `OBJECT_STORAGE_BACKEND=s3` and the `OBJECT_STORAGE_*` variables documented in [R2 object storage](./R2_OBJECT_STORAGE.md) when enabling private R2 storage.
- `MAX_UPLOAD_MB` and `MAX_AUDIO_DURATION_SECONDS`: optional application
  limits; defaults are 250 MB and 900 seconds.

Do not commit secrets or paste them into pull requests. Add them in the Vercel
project's Environment Variables settings.

## Services that are not deployed by this Vercel configuration

The Celery consumers are separate processes and are not part of the three HTTP
services above:

- `services/worker` consumes the default analysis/processing/mixdown queue.
- `services/separation-worker` consumes the `separation` queue and downloads
  model weights.

Deploy and run both workers on a persistent worker/container platform, with the
same PostgreSQL and Redis services as the API. The separation worker also needs
a persistent model cache. Do not try to run Celery workers inside a Vercel
Function request.

## Important production-readiness limitation

The API and browser now support private Cloudflare R2 uploads. With
`OBJECT_STORAGE_BACKEND=s3`, the browser uploads directly to R2 using a
short-lived, object-scoped URL; the API validates and promotes the object before
creating its asset record. Configure the same `OBJECT_STORAGE_*` settings in
the API and both workers; see [R2 object storage](./R2_OBJECT_STORAGE.md).
Local storage remains the default for development. Configure the bucket CORS
policy for the exact web origin.

Vercel Functions have request-body limits; direct-to-object-storage uploads are
the appropriate design for audio files rather than proxying large uploads
through a function.

## Local verification

Install the Vercel CLI and Docker, then run:

```bash
vercel dev
```

Vercel runs the configured services together and injects service-binding
variables locally. For local Compose development, the existing
`docker-compose.yml` remains the supported path; its `SONIQ_API_URL` points
to `http://api:8000` inside the Compose network.

## Rollout checklist

1. Confirm the Vercel account/project has access to Vercel Services (availability
   may depend on account access and plan).
2. Select external PostgreSQL and Redis providers, then configure their
   connection strings for the API and both workers.
3. Configure a private R2 bucket, scoped credentials, exact-origin CORS, and
   an incoming-object lifecycle rule as described in
   [R2 object storage](./R2_OBJECT_STORAGE.md).
4. Deploy both persistent workers with the same database, Redis, and R2
   configuration; verify that the separation worker has persistent model cache.
5. Deploy a Preview and verify `/`, `/api/health`, the MCP Streamable HTTP
   handshake at `/mcp`, direct audio upload, analysis, processing, and source
   separation before enabling Production.
