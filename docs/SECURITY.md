# Security baseline

## Required configuration

- Copy `.env.example` to `.env` and replace the database password, `API_KEY`, and MCP token with unique high-entropy secrets.
- Docker Compose requires `POSTGRES_PASSWORD` to be set; it deliberately has no weak fallback password. Startup fails early when it is missing.
- Keep `POSTGRES_PASSWORD` and the password embedded in `DATABASE_URL` synchronized when configuring the deployment.
- Protected API endpoints fail closed with HTTP 503 when `API_KEY` is absent. A missing or invalid bearer token receives HTTP 401.
- Keep the API, MCP, and web development ports bound to loopback. Do not remove the `127.0.0.1` host binding for a private local deployment.
- Never commit `.env`, model credentials, storage credentials, or real user audio.

## Current protections

- Upload size and duration limits are enforced by the API.
- Uploaded media is probed with FFprobe; extension and client-provided MIME type are not treated as proof that a file is valid audio.
- Asset downloads are scoped to the asset's project and resolved paths are checked to remain inside that project's storage directory.
- Separation model names are allow-listed and generated artifacts are checked against the per-job output directory.
- API key comparisons use constant-time comparison.

## Remaining production requirements

The current single shared API key is suitable only for a private single-operator instance. It is not multi-user authentication or project ownership. Before public or multi-user deployment, implement user identity, project-level authorization, private object storage with short-lived signed URLs, malware scanning, per-user quotas, rate limiting, audit events, secret rotation, TLS termination, backup/restore tests, and operational monitoring. Do not expose the service publicly until these gates are implemented and reviewed.
