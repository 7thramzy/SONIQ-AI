# SONIQ AI Architecture

## Reusable component boundary

packages/audio_core is the reusable engine layer. It defines stable analysis and source-separation contracts with replaceable adapters. The engine has no dependency on FastAPI, MCP, Celery, Next.js or cloud storage.

```text
Studio UI ─┐
AI Agent ──┼──> FastAPI API ──> Redis jobs ──> Worker(s) ──> packages/audio_core
Batch jobs ┘          ▲              │                          │
                      └──── job/result/status ◄─────────────────┘
             MCP Server ─┘
```

## Services

- Web: Next.js, TypeScript, RTL-first UI.
- API: FastAPI project, asset and job endpoints.
- MCP: orchestration tools over the API.
- Analysis worker: lightweight CPU analysis.
- Separation worker: optional isolated CPU worker on its own Celery queue.
- Audio core: replaceable analysis and separation adapters with stable input/output contracts.
- Storage/queue: PostgreSQL metadata, shared audio volume for local development, Redis-backed Celery jobs, persistent model cache volume, and an implemented S3-compatible private object-storage adapter with presigned direct uploads. Production bucket configuration, operational validation, and signed download delivery remain deployment gates.

## Reusable audio components

- `AudioAnalyzer` contract: duration, signal, tempo and continuous pitch features.
- `SourceSeparator` contract: accepts an input asset and returns generated stem artifact paths.
- `LibrosaAudioAnalyzer`: first CPU analysis adapter.
- `AudioSeparatorAdapter`: optional adapter around the audio-separator Python package. The heavy dependency runs only in the isolated separation worker, not in the API or MCP process.

Separation requests are queued on the dedicated `separation` queue. The opt-in Compose profile is started with `docker compose --profile separation up --build`. The first run may download model weights into a persistent volume. Generated stems are registered as new project assets and linked to the originating job. CI builds the isolated worker image separately; it does not download model weights or claim inference quality. End-to-end inference still requires a representative user-authorized audio fixture and model-cache download.

## Core invariants

1. Original uploads are immutable.
2. Every render must be a new version with provenance and processing settings.
3. Long-running tasks are asynchronous.
4. Do not claim a feature is complete until automated tests and a real audio fixture pass.
5. Preserve continuous pitch estimates and quarter-tone intervals; do not quantize Arabic singing to 12-TET by default.
6. Maqam classification must expose confidence and uncertainty.
7. Never expose host filesystem paths or arbitrary shell execution to users.
8. Model outputs are estimates; provide review before using stems in a final mix.

## Current analysis adapter

`LibrosaAudioAnalyzer` extracts duration, sample rate, channels, estimated tempo, RMS, peak, spectral centroid, rolloff, zero-crossing rate and a bounded continuous F0 estimate. The F0 segment is limited to 45 seconds to keep CPU jobs predictable. The result includes a uniformly sampled F0 contour (up to 600 points), matching timestamps, and a voiced-frame ratio; unvoiced frames remain null. Tempo/confidence are heuristics. No maqam identification or singing alignment is claimed.

## Current separation adapter

`AudioSeparatorAdapter` uses an allow-listed model name, a dedicated persistent model cache, per-job output directories and output-path validation. It is CPU-capable but resource-intensive; concurrency is intentionally one worker job. Model weights have separate terms from the package code and must be reviewed independently. Arabic vocal preservation and artifact quality still need evaluation with representative, user-authorized recordings.

## MCP contract

MCP exposes project/asset/job operations and dispatches analysis/separation jobs through FastAPI. The API/worker executes the reusable engine. Planned tools include vocal alignment, mix-plan generation, effect application, rendering, mastering, version comparison and export. Tools are added only when their underlying operation exists and is tested.

## Security boundary

Protected API routes now fail closed: if `API_KEY` is missing, requests receive HTTP 503 instead of silently bypassing authentication; malformed or incorrect bearer credentials receive HTTP 401. The shared secret is compared with constant-time comparison. The API, MCP and web ports in the local Compose configuration bind to loopback only. Health and readiness probes remain unauthenticated for container orchestration.

This is still a single-operator bootstrap, not multi-user authentication or project ownership. Local Compose storage is not production private storage. Before public deployment: add real user auth and ownership checks, configure and validate a private object-storage bucket and signed download delivery, add malware scanning, per-user quotas, rate limits, audit events, TLS, backup/restore testing and secret rotation. See `docs/SECURITY.md`. Do not expose API/MCP ports publicly yet.

## Arabic continuous-pitch descriptors

The CPU analyzer keeps F0 estimates continuous and reports an exploratory `quarter_tone_frame_ratio`: the share of voiced frames within a configurable cents tolerance of a 50-cent offset from the nearest 12-TET semitone grid, referenced to A4=440 Hz. This is a signal descriptor only. It is not a maqam classifier and can be influenced by glides, vibrato, tuning drift, and pitch-tracking errors. It must not be used to label a performance's maqam without a separately evaluated model and expert-reviewed dataset.

The compact contour is intended for waveform/pitch-lane visualization and later vocal inspection. Its timestamps are relative to the analyzed audio segment; values are Hz and are not rounded to note names. The 600-point cap bounds API payload size while retaining the analyzed segment's first and last sample positions. The voiced-frame ratio is a tracking-coverage indicator, not a vocal-quality score.

### Exploratory vocal ornament descriptors

The analysis contract also exposes a sustained-direction glide-frame ratio and an exploratory vibrato rate/extent estimate. Glide runs require sustained directional motion so individual vibrato half-cycles are less likely to be counted as glides. Vibrato is estimated from the strongest contiguous voiced segment after linear-trend removal, using a 3–9 Hz spectral peak. Short, irregular or interrupted contours may return null. These metrics are aids for inspection only and require evaluation against expert-annotated Arabic vocal recordings before they can support automated editing.

### Voiced phrase segmentation

The analysis result includes up to 100 voiced-phrase intervals derived from the full-resolution F0 track. Short tracker dropouts (default <=180 ms) are merged into a phrase; longer unvoiced gaps split phrases, and segments shorter than 250 ms are omitted. Each interval includes start/end/duration, median F0 and 10th/90th percentile F0. This is voiced-activity segmentation only: it does not identify syllables, words, breaths with certainty, or musical note boundaries. The UI presents these intervals for manual inspection.

### Stable pitch-region candidates

The analysis contract exposes up to 200 `pitch_event_candidates`. The detector applies a short median filter to continuous F0 and emits regions with a low local cents-per-second slope for at least 120 ms by default. Rapid transitions and unvoiced frames are excluded; output includes timing, median Hz, pitch spread and median slope. These are stable-region candidates for human review, not note transcription, note-onset detection, syllable alignment or maqam identification. Thresholds require calibration on annotated Arabic vocal material.

## Authenticated audio preview

The API exposes `GET /v1/projects/{project_id}/assets/{asset_id}/content` behind the existing bearer-key dependency. It verifies that the asset belongs to the requested project and serves only the stored file resolved beneath that project's storage directory. The web client fetches the content with its in-memory key and creates a browser object URL for native audio playback. This is a development preview path; shared-key auth is not per-user authorization and production delivery should move to short-lived signed object-storage URLs.

### Compact waveform envelope

The analysis contract includes up to 1,200 RMS envelope samples with matching timestamps. The web studio renders this as a bounded waveform overview above the voiced-phrase and pitch-region lanes. It is a visual amplitude envelope, not a sample-accurate editor or spectrogram; the original audio remains separately playable.

## Non-destructive DSP starter

`packages/audio_core/processing.py` provides a pure array-in/array-out starter chain with optional high-pass filtering, an envelope-following compressor, makeup gain and explicit peak normalization. The authenticated API accepts bounded settings at `POST /v1/projects/{project_id}/assets/{asset_id}/process`; MCP exposes the same operation as `process_audio`. Celery reads the source, processes mono/stereo decoded audio and writes a new PCM-24 WAV beneath a job-specific `processed/` directory. A new Asset record and job provenance record the source ID, output ID and settings. The asset-content endpoint permits safe nested paths only when their resolved location remains inside the project directory. The web UI requires an explicit user click to queue the render and provides playback/download of the new copy. The uploaded source is never overwritten. This remains a starter cleanup chain—not a production compressor/mastering engine—and has not been tuned against real Arabic vocal material.

## Non-destructive stem mixdown

`packages/audio_core/mixing.py` provides a reusable array-level mixer for mono/stereo stems. It applies bounded per-stem dB gain, duplicates mono to stereo when needed, zero-pads shorter files to the longest input and can apply an explicit peak ceiling. It never mutates input arrays. The API validates project membership and queues an asynchronous mixdown job; the worker requires a common sample rate, writes a new PCM-24 WAV under a job-specific directory and records source/stem/output IDs and the exact settings snapshot in job provenance. The original upload and separated stems are not overwritten. The MCP tool `mixdown_audio` exposes the same operation. The web studio sends its current gain/mute/solo choices, polls the job, previews the result and offers WAV download. Recent project jobs are available through the API and shown in the studio. This is synchronized offline summing of already-separated stem files, not a live synchronized multitrack player, editable reusable mix-plan library, or mastering chain.

### Analysis coverage guard and runtime smoke

The Librosa adapter rejects invalid sample-rate/pitch-window configuration and continues to reject clips shorter than 0.5 seconds. When voiced F0 coverage is below 35% (or unavailable), the result adds an explicit warning so consumers do not over-interpret pitch and ornament descriptors from sparse tracking. This warning is a guardrail, not a calibrated confidence score.

CI includes a Compose runtime smoke script that starts PostgreSQL, Redis, the API and the analysis worker, then creates a project, uploads a generated WAV fixture, queues analysis, polls the job and checks the serialized result. This verifies the service-to-worker path with synthetic material; it does not replace evaluation on consented, expert-annotated Arabic vocals.
