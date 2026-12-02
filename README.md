# SONIQ AI

**Arabic-first, cloud-based AI audio engineering studio with an MCP interface.**

SONIQ AI is designed to help analyze, organize, mix, and master user-provided audio, with special attention to Arabic singing, maqamat, quarter tones, melisma, zaffat, and sheilat.

> Current status: foundation/bootstrap in progress. Audio processing features are not yet production-ready.

## Product pillars

- Arabic-first UX (RTL) and Arabic-aware audio analysis.
- Cloud processing with queued, observable jobs.
- Immutable originals and versioned renders.
- MCP server exposing safe, authenticated studio actions to compatible agents.
- Private-first deployment, designed to support multi-user operation later.

## Planned workspace

- `apps/web` — Next.js studio UI.
- `services/api` — FastAPI application and job API.
- `services/mcp` — MCP server; orchestration only, no heavy DSP in tool calls.
- `services/worker` — asynchronous audio processing workers.
- `packages/audio-core` — reusable analysis and DSP adapters.
- `docs` — architecture, security, roadmap, and audio-quality notes.

## Development

The initial bootstrap will add local development services and health checks. See [Architecture](docs/ARCHITECTURE.md) and [Roadmap](docs/ROADMAP.md).

Never commit secrets, API keys, uploaded audio, model weights, or generated renders.
