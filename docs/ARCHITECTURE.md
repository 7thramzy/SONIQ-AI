# SONIQ AI Architecture

## System boundary

The web studio and MCP server are clients of the same backend API. The MCP server authenticates the caller, validates inputs, creates jobs, and returns job identifiers. It does not perform long-running audio processing inside MCP requests.

```text
Browser / AI Agent
       |             |
   Web Studio     MCP Server
       |             |
       +------ API --+
                |
        PostgreSQL + Object Storage
                |
          Redis Job Queue
                |
          Audio Workers
                |
       Versioned Audio Outputs
```

## Services

- **Web:** Next.js, TypeScript, accessible RTL-first UI.
- **API:** FastAPI; authentication, projects, assets, jobs, versions, audit events.
- **MCP:** authenticated tool surface over the API.
- **Workers:** isolated CPU/GPU workloads for decoding, analysis, separation, DSP, mixing, and rendering.
- **Storage:** object storage for audio; relational database stores metadata only.
- **Queue:** Redis-backed asynchronous work dispatch.

## Core invariants

1. Original uploads are immutable.
2. Every render is a new version with provenance and processing settings.
3. Long-running tasks are asynchronous and idempotent.
4. All project and asset access is ownership-checked.
5. Signed object URLs are short-lived; host filesystem paths are never exposed.
6. Destructive actions and external sharing require explicit user confirmation.
7. Resource limits and usage budgets are enforced before expensive jobs.

## Audio and Arabic requirements

Analysis must preserve continuous pitch information. Do not quantize Arabic singing to twelve-tone equal temperament by default. Store F0 curves and cents/semitone deviations so quarter-tone movement, slides, ornamentation, and melisma remain inspectable. Maqam classification is advisory and must expose confidence and uncertainty.

Reference matching should distinguish broad mastering characteristics (loudness, tonal balance, stereo image, dynamics) from arrangement reconstruction. The system must not promise that mastering matching recreates an arrangement.

## MCP tool contract (planned)

- project: create/list/get
- assets: upload-intent/register/list
- analysis: analyze-audio, analyze-reference, get-analysis
- jobs: get-job, cancel-job
- audio: separate-stems, render-mix, master-audio, compare-versions, export-audio

MCP tools enqueue work through the API and return a job ID. Status/result retrieval is separate. Every tool is scoped to the authenticated user's project permissions.

## Security

- Private authentication required for all non-health routes.
- No public unauthenticated MCP endpoint.
- Validate MIME type, decoded media format, duration, channels, and file size.
- Store uploads in isolated object-storage keys.
- Never accept arbitrary filesystem paths, shell commands, or user-supplied executable arguments.
- Keep secrets in deployment environment variables, never in Git.
