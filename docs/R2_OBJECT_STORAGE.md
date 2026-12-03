# Cloudflare R2 object storage

SONIQ AI supports private Cloudflare R2 buckets through the S3-compatible API.
Local filesystem storage remains the default for development and existing tests.

## Environment variables

Set these variables in the API **and both Celery worker** environments. Use the
same values in each process so API uploads, worker processing, and asset downloads
refer to the same private bucket.

| Variable | Local default / R2 value |
| --- | --- |
| `OBJECT_STORAGE_BACKEND` | `local` or `s3` |
| `OBJECT_STORAGE_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` |
| `OBJECT_STORAGE_BUCKET` | Private bucket name |
| `OBJECT_STORAGE_ACCESS_KEY_ID` | R2 S3 API access key ID |
| `OBJECT_STORAGE_SECRET_ACCESS_KEY` | R2 S3 API secret |
| `OBJECT_STORAGE_REGION` | `auto` |
| `STORAGE_DIR` | `/data` (worker scratch/cache and local mode) |

For R2, set `OBJECT_STORAGE_BACKEND=s3`, the account-specific endpoint, bucket,
access key, secret, and region `auto`. Create an R2 API token limited to the
required bucket and object read/write permissions. Keep the bucket private.
Never commit credentials or paste them into source control, issues, or chat.

## Data flow

- The API validates an uploaded audio file in a temporary local file, then stores
  it under `<project_id>/<stored_name>` in R2.
- Asset content is streamed from the private bucket through the authenticated API.
- Celery workers download inputs to their local scratch directory, run existing
  audio tools, then upload rendered/mixed/separated outputs before committing the
  corresponding asset metadata.
- PostgreSQL continues to store metadata and the relative `stored_name`; Redis
  continues to queue work.

All services must share the same PostgreSQL, Redis, and R2 configuration.
Workers still require persistent process hosting; they are not deployed by the
Vercel HTTP service configuration.

## Current upload limitation

The existing browser upload still posts multipart data through FastAPI. This
works on local/container deployments but can encounter Vercel request-body
limits for large audio. Before enabling large production uploads through Vercel,
add a short-lived, object-scoped presigned PUT/finalize flow so browsers upload
directly to the private bucket. Do not make the bucket public to work around
request limits. Configure R2 CORS for the exact deployed web origins when that
direct-upload flow is introduced.

## Local development

Leave `OBJECT_STORAGE_BACKEND=local` (the default) and continue using Docker
Compose with the shared `/data` volume. No R2 account or credentials are
required for local development.
