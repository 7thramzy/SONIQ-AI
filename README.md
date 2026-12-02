# SONIQ AI

**Arabic-first, cloud-based AI audio engineering studio with a reusable audio engine and MCP interface.**

SONIQ AI is designed to analyze and process user-provided audio, with special attention to Arabic singing, maqamat, quarter tones, melisma, zaffat, and sheilat.

> Current status: working foundation plus first CPU audio-analysis adapter. This is not yet a complete mixing/mastering studio or production deployment.

## Reusable architecture

- packages/audio_core — reusable, UI/MCP-independent analysis contracts and replaceable engine adapters.
- services/api — FastAPI project, asset and asynchronous job API.
- services/worker — background execution of audio-core components.
- services/mcp — MCP tools that orchestrate the same API and workers; no heavy DSP inside MCP calls.
- apps/web — Arabic RTL studio interface.

The same audio-core component can be reused by the web-backed worker, MCP-triggered workflows, batch processing and future integrations without duplicating DSP code.

## Implemented audio analysis

The first LibrosaAudioAnalyzer adapter reports decoded duration, sample rate, channels, estimated tempo, RMS, peak, spectral centroid, spectral rolloff, zero-crossing rate and continuous F0 estimates from a bounded segment. Pitch is not snapped to twelve-tone equal temperament. These are estimates, not a maqam classifier; validate on real Arabic vocals before relying on them.

## Not implemented yet

Maqam recognition, source separation, singing alignment, effects, mixing, mastering, reference matching, versioned renders, export, multi-user authentication and production-grade private storage remain future work.

See docs/ARCHITECTURE.md and docs/ROADMAP.md. Never commit secrets, uploaded audio, model weights or generated renders.
