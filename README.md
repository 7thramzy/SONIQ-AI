# SONIQ AI

**Arabic-first, cloud-based AI audio engineering studio with an MCP interface.**

SONIQ AI is being built to analyze and process user-provided audio, with special attention to Arabic singing, maqamat, quarter tones, melisma, zaffat, and sheilat.

> Status: early MVP foundation. The currently implemented audio operation is asynchronous media metadata probing with FFprobe. Full mixing, mastering, source separation, BPM, pitch and maqam analysis are not implemented yet.

## Run locally

Requirements: Docker Engine + Docker Compose.

1. Copy `.env.example` to `.env`.
2. Change the local database password.
3. For isolated local testing, keep `API_KEY` blank. Before exposing any service beyond localhost, configure a long random API key and add a proper user-authentication gateway.
4. Run `docker compose up --build`.
5. Open the studio at `http://localhost:3000`; API health is at `http://localhost:8000/health`.

The API stores uploaded audio in a Docker volume and metadata in PostgreSQL. Redis queues background jobs. The worker probes audio using FFprobe. The MCP service exposes project, asset, analysis-job, and job-status tools using Streamable HTTP.

## Current services

- `apps/web`: Arabic RTL Next.js upload and job-status interface.
- `services/api`: FastAPI project, upload, and job endpoints.
- `services/worker`: Celery worker for asynchronous FFprobe metadata analysis.
- `services/mcp`: MCP tools that dispatch jobs through the API.
- `postgres`, `redis`: metadata and queue services.

## Important limitations

- This is not yet a production-ready multi-user service. The API key is a single-instance gate, not per-user identity or project ownership.
- The browser MVP is intended for isolated local use. Do not publish the API or MCP ports to the public internet before implementing proper authentication, authorization, TLS, rate limiting, and private object storage.
- Upload validation currently checks the filename extension and FFprobe later validates decodability; production must add content-signature checks, malware scanning, quotas, and object-storage signed uploads.
- BPM, F0/pitch, Arabic maqam detection, stem separation, effects, mixing, mastering, and export are planned, not claimed as working features.
- Original uploads are kept separate from derived output; future render operations must remain non-destructive.

See [Architecture](docs/ARCHITECTURE.md) and [Roadmap](docs/ROADMAP.md).
