# Roadmap

## Phase 0 — Foundation
- [x] Confirm repository and default branch.
- [x] Create isolated bootstrap branch.
- [ ] Establish monorepo layout and local development stack.
- [ ] Add API, worker, MCP, and web health checks.
- [ ] Add CI lint/type/test/build gates.

## Phase 1 — Secure project and asset workflow
- [ ] Authentication and project ownership.
- [ ] Upload intents and private object storage.
- [ ] Asset metadata, validation, and immutable originals.
- [ ] Job queue, status, cancellation, and audit log.

## Phase 2 — Audio analysis
- [ ] Decode/probe, duration, sample rate, channels.
- [ ] BPM/tempo and section analysis with confidence.
- [ ] Loudness, peak, true-peak, spectrum, stereo analysis.
- [ ] Continuous F0/pitch curves and Arabic quarter-tone-aware representation.
- [ ] Reference comparison report.

## Phase 3 — Audio processing
- [ ] Source separation adapter and model evaluation.
- [ ] Vocal cleanup and timing tools.
- [ ] Non-destructive effects chain.
- [ ] Mix rendering and version comparison.
- [ ] Mastering and export quality checks.

## Phase 4 — MCP and agent workflows
- [ ] Authenticated MCP server.
- [ ] Project/asset/analysis/job tools.
- [ ] Approval mode and safe automatic mode.
- [ ] Tool contract tests and permission tests.

## Phase 5 — Studio experience
- [ ] RTL-first project dashboard.
- [ ] Upload and asset browser.
- [ ] Waveform/timeline and stem mixer.
- [ ] Analysis panels and mix-plan editor.
- [ ] A/B preview, version history, export.

## Release gates
A feature is not marked complete until automated tests pass and a real audio fixture has been processed end-to-end. Do not label a stub or mocked adapter as working audio processing.
