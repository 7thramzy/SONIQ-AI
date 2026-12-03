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
| `OBJECT_STORAGE_PRESIGN_EXPIRES_SECONDS` | `300` (30–900 seconds) |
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

## Browser direct upload

When R2 is enabled, the web app requests a short-lived, object-scoped presigned
PUT URL, uploads the file directly to the private bucket, then asks the API to
finalize it. The API checks object size, downloads it to a temporary file, runs
the same audio validation as multipart uploads, and only then creates the asset
record. Local development automatically retains the multipart fallback.

In the R2 bucket settings, configure CORS for the exact browser origin(s) used
by the deployed web app: allow method `PUT` and request header `Content-Type`.
Do not use wildcard origins for a production app. Keep the bucket private; the
presigned URL grants access only to one generated object key for a short period.
The expiry defaults to 300 seconds and is bounded by the API to 30–900 seconds. The presigned URL signs the expected content type and targets an `incoming/` key only. The API independently compares the stored byte count with the declared size and configured upload limit during finalization, deleting objects that do not pass validation. After validation, the API promotes the object to a separate `original/` key, so an unexpired PUT URL cannot overwrite the registered asset. Configure an R2 lifecycle rule to delete abandoned `incoming/` objects after one day.

## Local development

Leave `OBJECT_STORAGE_BACKEND=local` (the default) and continue using Docker
Compose with the shared `/data` volume. No R2 account or credentials are
required for local development.
