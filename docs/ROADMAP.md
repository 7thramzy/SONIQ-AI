# Roadmap

## Phase 0 — Foundation
- [x] Monorepo, API, worker, MCP and RTL web skeleton.
- [x] Docker Compose image build validation in CI.
- [x] Python contract tests.
- [x] Runtime health checks and full Compose smoke test (upload → queued analysis → completed result passed on the previous CI head).

## Phase 1 — Reusable engine and first analysis
- [x] Stable reusable AudioAnalyzer protocol and result contract.
- [x] First librosa CPU adapter.
- [x] Worker invokes the shared audio-core package.
- [x] Synthetic WAV fixture test for duration, channels and continuous F0.
- [x] Synthetic quarter-tone analyzer fixture and invalid-configuration/short-audio guards.
- [ ] Real Arabic vocal/reference fixture validation and calibration.
- [ ] BPM/tempo and section-boundary evaluation on real material.
- [ ] More robust loudness/true-peak and stereo analysis.

## Phase 2 — Source separation
- [x] Reusable SourceSeparator contract and audio-separator adapter.
- [x] Isolated Celery separation queue and opt-in CPU worker profile.
- [x] API and MCP job dispatch for source separation.
- [x] Register generated stems as project assets with job provenance.
- [x] Build isolated separation worker image in CI (dedicated image-build job passed on PR #3 HEAD).
- [ ] End-to-end inference on a real user-authorized audio fixture.
- [ ] Evaluate bleed, artifacts, Arabic vocal preservation and model alternatives.

## Phase 3 — Secure project and asset workflow
- [ ] Per-user authentication and project ownership.
- [x] S3-compatible private object-storage adapter, scoped presigned upload URLs, validation and promotion to immutable final keys.
- [ ] Production bucket configuration, signed download delivery, and end-to-end Preview validation.
- [x] Shared API-key authentication fails closed when the secret is missing and rejects malformed/invalid bearer credentials.
- [x] Local API, MCP and web ports bind to loopback by default.
- [x] Documented secret setup, upload validation, path checks and remaining production security gates.
- [ ] Malware scanning, per-user quotas, rate limiting and audit log.
- [ ] Job cancellation, retry policy and idempotency.

## Phase 4 — Arabic-aware audio intelligence
- [x] Bounded continuous F0 contour and voiced-frame ratio in the analysis contract.
- [x] Pitch visualization in the web studio.
- [x] Exploratory quarter-tone frame-ratio descriptor (not a maqam classifier).
- [x] Exploratory glide and vibrato descriptors with synthetic signal tests.
- [x] Stable-pitch-region candidate detector and review list (heuristic; not note transcription).
- [ ] Evaluate phrase, glide, vibrato and pitch-region candidates on expert-annotated Arabic vocals.
- [ ] Maqam model with confidence, uncertainty and expert-reviewed dataset.
- [ ] Vocal/reference alignment and singing-specific evaluation.

## Phase 5 — Audio processing
- [x] Reusable non-destructive DSP starter chain (high-pass, compressor, gain and optional peak normalization) with synthetic tests.
- [x] Expose bounded processing settings through asynchronous API and MCP jobs; render a new versioned WAV asset without overwriting the source.
- [x] Add API/worker integration tests and run a synthetic end-to-end audio render fixture in CI.
- [ ] Validate render quality on consented real Arabic vocal recordings.
- [ ] Vocal cleanup and non-destructive effects chain evaluated on real Arabic vocals.
- [x] Asynchronous stem mix rendering to a new WAV asset with source/stem provenance and bounded per-stem gain (version comparison remains open).
- [ ] Mastering and export quality checks.

## Phase 6 — MCP and Studio workflows
- [x] MCP project, asset listing, analysis dispatch, processing, separation and job status tools.
- [ ] Analyze / Assist / Auto Engineer modes with explicit approval semantics.
- [x] Authenticated original-audio preview and interval timeline for voiced phrases and stable-pitch candidates.
- [x] Compact waveform-envelope visualization on the audio preview timeline.
- [x] Original-versus-processed A/B playback in the web studio.
- [x] Stem mixer and reusable mix-plan editor (per-stem audition, gain, mute, solo, saved-plan create/apply/update/delete, and asynchronous WAV mixdown). Synchronized start/pause is implemented; long-session drift and device behavior still require real browser/device validation.
- [x] Asset-version browsing and preview selection for immutable uploaded/processed/separated/mixed assets, with creation timestamps, recent job history and WAV download.
- [ ] Named export profiles, packaged restore workflows and full session-state rollback.

## Release gates
A feature is not marked complete until automated tests pass and a representative real audio fixture has been processed end-to-end. Never label a stub or mocked adapter as working audio processing.
