# SONIQ AI Architecture

## Reusable component boundary

packages/audio_core is the reusable engine layer. It defines a stable AudioAnalyzer protocol and serializable AudioAnalysisResult contract. Concrete adapters (currently LibrosaAudioAnalyzer) implement that contract. The engine has no dependency on FastAPI, MCP, Celery, Next.js or cloud storage.

```text
Studio UI ─┐
AI Agent ──┼──> FastAPI API ──> Redis jobs ──> Worker ──> packages/audio_core
Batch jobs ┘          ▲              │                         │
                      └──── job/result/status ◄────────────────┘
             MCP Server ─┘
```

## Services

- Web: Next.js, TypeScript, RTL-first UI.
- API: FastAPI project, asset and job endpoints.
- MCP: orchestration tools over the API.
- Workers: isolated CPU/GPU jobs.
- Audio core: replaceable analysis/DSP adapters with stable input/output contracts.
- Storage/queue: PostgreSQL metadata, shared audio volume for local development, Redis-backed Celery jobs. Production object storage is still pending.

## Core invariants

1. Original uploads are immutable.
2. Every render must be a new version with provenance and processing settings.
3. Long-running tasks are asynchronous.
4. Do not claim a feature is complete until automated tests and a real audio fixture pass.
5. Preserve continuous pitch estimates and quarter-tone intervals; do not quantize Arabic singing to 12-TET by default.
6. Maqam classification must expose confidence and uncertainty.
7. Never expose host filesystem paths or arbitrary shell execution to users.

## Current audio-core adapter

LibrosaAudioAnalyzer currently extracts duration, sample rate, channels, estimated tempo, RMS, peak, spectral centroid, rolloff, zero-crossing rate and a bounded continuous F0 estimate. The F0 segment is limited to 45 seconds to keep CPU jobs predictable. Tempo/confidence are heuristics. No maqam identification, separation, singing alignment, mixing or mastering is claimed.

## MCP contract

MCP exposes project/asset/job operations and dispatches jobs through FastAPI. The API/worker executes the reusable engine. Planned tools include analysis, reference analysis, separation, vocal alignment, mix-plan generation, effect application, rendering, mastering, version comparison and export. Tools are added only when their underlying operation exists and is tested.

## Security boundary

Current bootstrap authentication is a single shared API key, not per-user identity or project ownership. Local Compose storage is not production private storage. Before public deployment: add real user auth, ownership checks, private object storage and signed URLs, strict media validation, quotas, TLS, rate limits, audit events and secret management. Do not expose API/MCP ports publicly yet.
