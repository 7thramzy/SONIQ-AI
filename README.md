# SONIQ AI

**Arabic-first, cloud-based AI audio engineering studio with a reusable audio engine and MCP interface.**

SONIQ AI is designed to analyze and process user-provided audio, with special attention to Arabic singing, maqamat, quarter tones, melisma, zaffat, and sheilat.

> Current status: foundation, CPU analysis adapter, asynchronous non-destructive DSP render jobs, an opt-in source-separation worker workflow, and a private S3-compatible object-storage adapter with direct browser upload support. A production deployment still requires external infrastructure configuration and end-to-end validation. This is not yet a complete mixing/mastering studio.

## Reusable architecture

- packages/audio_core — reusable, UI/MCP-independent analysis and source-separation contracts with replaceable adapters.
- services/api — FastAPI project, asset and asynchronous job API.
- services/worker — lightweight analysis worker.
- services/separation-worker — optional, isolated CPU source-separation worker.
- services/mcp — MCP tools that orchestrate the API and workers; no heavy DSP inside MCP calls.
- apps/web — Arabic RTL studio interface.

The same audio-core components can be reused by web workflows, MCP-triggered workflows, batch processing and future integrations without duplicating DSP code.

## Implemented analysis

The LibrosaAudioAnalyzer reports decoded duration, sample rate, channels, estimated tempo, RMS, peak, spectral centroid, spectral rolloff, zero-crossing rate and continuous F0 estimates from a bounded segment. Pitch is not snapped to twelve-tone equal temperament. These are estimates, not a maqam classifier.

## Audio preview

The studio can fetch an uploaded original through the authenticated asset-content endpoint and play it in the browser. After analysis, it renders a compact RMS waveform envelope and overlays voiced-phrase and stable-pitch candidate intervals on a timeline. The original asset remains unchanged; this is a review aid, not a multitrack editor.

## Processing engine foundation

A reusable non-destructive DSP starter component is available in `packages/audio_core/processing.py` (high-pass filter, compressor, makeup gain and optional peak normalization). The API and MCP expose bounded settings through asynchronous render jobs. Each completed job writes a new PCM-24 WAV asset under a job-specific version directory and records the source asset, output asset and settings in job provenance; the uploaded original is never overwritten. The RTL interface exposes these controls and an in-browser preview/download of the rendered copy. This is a basic cleanup chain, not a production mastering engine; real Arabic-vocal evaluation and richer effects remain outstanding.

## Source separation

A reusable SourceSeparator contract and an adapter for the audio-separator Python package are wired to an isolated Celery queue. Start the optional worker with:

```bash
docker compose --profile separation up --build
```

The separation worker uses CPU mode and caches downloaded model files in the persistent `soniq_models` volume. First use downloads model weights and may take substantial time and memory. The API/MCP call only queues a job; stems are registered as new project assets when processing completes. The selected model is a starting point and must be evaluated on representative Arabic vocals before production use. The package code and model weights can have different terms; verify the selected model's terms before deployment.

## Private object storage

The API supports local development storage and a Cloudflare R2-compatible S3 backend. When configured, browser uploads use short-lived presigned URLs; the API validates uploaded audio before promoting it to a finalized object key. The API and both workers must share the same storage configuration. See [R2 setup](docs/R2_OBJECT_STORAGE.md) and the [deployment guide](docs/VERCEL_DEPLOYMENT.md). No production bucket or credentials are included in the repository.

## Not implemented yet

Maqam recognition, singing alignment, richer effects, mastering, reference matching, robust version comparison, multi-user authentication, and a verified production deployment remain future work. Basic asynchronous stem mixdown is implemented; synchronized live multitrack playback and reusable editable mix plans are not.

See docs/ARCHITECTURE.md and docs/ROADMAP.md. Never commit secrets, uploaded audio, model weights or generated renders.

### Stem mixdown

After a source-separation job completes and its stem assets are available, the API/MCP can queue an asynchronous mixdown. The studio applies the current per-stem gain, mute and solo state, creates a new WAV asset, and provides preview/download. The job retains the exact settings and source/stem/output asset IDs. This is a non-destructive offline mixdown; synchronized live multitrack playback, editable reusable mix-plan templates and mastering remain future work.
