# Roadmap

## Phase 0 — Foundation
- [x] Repository and isolated work branch.
- [x] Monorepo architecture and local Docker services.
- [x] API project/asset/job skeleton.
- [x] Celery worker with FFprobe metadata analysis.
- [x] MCP server with project, asset and job tools.
- [x] Arabic RTL browser upload/status MVP.
- [ ] Execute Docker build and end-to-end fixture test.
- [ ] Configure CI dependency, lint, typecheck and integration gates.

## Phase 1 — Secure project and asset workflow
- [ ] Per-user authentication and project-level authorization.
- [ ] Private object storage and signed upload/download URLs.
- [ ] MIME/signature validation, malware scanning, quotas and audit log.
- [ ] Job idempotency, retries, cancellation and retention policy.

## Phase 2 — Audio analysis
- [ ] BPM/tempo and section analysis with confidence.
- [ ] Loudness, true peak, spectrum, stereo and dynamics.
- [ ] Continuous F0/pitch curves and Arabic quarter-tone-aware representation.
- [ ] Reference comparison report and confidence-aware maqam suggestions.

## Phase 3 — Audio processing
- [ ] Source separation adapter and model evaluation.
- [ ] Vocal cleanup and timing tools.
- [ ] Non-destructive effects chain and stem mixer.
- [ ] Mix rendering, mastering and export quality checks.

## Phase 4 — MCP and agent workflows
- [x] Initial MCP server and asynchronous tool contracts.
- [ ] Authentication propagation and per-project authorization.
- [ ] Approval mode, safe automatic mode, cancellation and progress.
- [ ] Tool contract and permission tests.

## Phase 5 — Studio experience
- [x] RTL-first upload and job status screen.
- [ ] Waveform/timeline and stem mixer.
- [ ] Analysis panels and mix-plan editor.
- [ ] A/B preview, version history and export.

A feature is complete only after automated tests pass and a real audio fixture has been processed end-to-end. A stub or mocked adapter must never be labelled as working audio processing.
