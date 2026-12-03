# Low-resource worker deployment profile

This profile prepares the analysis/processing worker for a small experimental
container. It does not claim that a free hosting tier can run the full SONIQ AI
stack or provide production availability.

## Split workloads

- `services/worker` handles analysis, DSP processing, and mixdown.
- `services/separation-worker` is a separate, optional image and consumes only
  the `separation` queue. It installs the CPU source-separation dependency and
  downloads/caches model weights, so it is substantially heavier.
- The API, PostgreSQL, Redis, and object storage remain independent services.

## Low-resource worker settings

The analysis worker defaults to one Celery process, one prefetched task, and
recycling its child after each task. Configure:

- `WORKER_CONCURRENCY=1`
- `WORKER_MAX_TASKS_PER_CHILD=1`

The separation worker also defaults to concurrency one and should be deployed
only on a host whose memory allowance has been measured against a real model run.
Do not co-locate it with the API or database in a 512 MB shared memory pool.

## Scale-to-zero limitation

A Celery worker connected to Redis does not automatically wake from zero when a
message is enqueued. The producer can enqueue while no consumer exists, but the
job remains pending until a worker starts. A hosting provider must expose a
supported start/wake API or scheduled/queue-depth autoscaler, and an adapter
must invoke it securely. This repository does not yet include a provider-specific
wake adapter; do not claim event-driven scale-to-zero until an end-to-end test
proves that enqueue -> worker wake -> task completion works.

For an experimental free-tier deployment, keep the analysis worker separate,
use a small test audio file, and monitor memory, CPU, cold-start delay, and task
retry behavior. Free-tier limits can change and may include inactivity stops,
shared memory/CPU ceilings, and a single background-process allowance. Check the
provider's current terms before deploying. Never place production user audio or
secrets in an unverified host.

## Local validation

Run only the lightweight worker alongside the existing local dependencies:

```bash
docker compose up --build -d postgres redis api worker
```

Run source separation only when the host has sufficient resources:

```bash
docker compose --profile separation up --build -d separation-worker
```

For production, all processes must share the same PostgreSQL, Redis, and R2
configuration. The API and both workers must receive the same object-storage
settings. Keep model cache persistent for the separation worker.
