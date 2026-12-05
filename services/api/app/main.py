import uuid
import json
import tempfile
from pathlib import Path

import redis
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .audio_validation import AudioValidationError, inspect_audio
from .config import settings
from .db import Base, engine, get_db
from .models import Asset, Job, MixPlan, Project
from .schemas import AudioMixRequest, AudioProcessRequest, AssetOut, JobOut, MixPlanCreate, MixPlanOut, ProjectCreate, ProjectUpdate, ProjectOut, UploadIntentCreate, UploadFinalize
from .security import require_api_key
from .tasks import analyze_asset, mixdown_assets, process_asset, separate_asset
from .storage import storage

# Local project directories are created on first upload by ObjectStorage.put_file.
# Avoid filesystem writes during module import so tests and serverless cold starts stay side-effect free.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="SONIQ AI API",
    version="0.4.0",
    description="Arabic-first cloud audio engineering backend",
)
AUDIO_CONTENT_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
}


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health():
    """Liveness probe: confirms the API process is serving requests."""
    return {"status": "ok", "service": "soniq-api"}


@app.get("/ready")
def readiness(db: Session = Depends(get_db)):
    """Readiness probe: verifies database and Redis connectivity."""
    try:
        db.execute(text("SELECT 1"))
        redis_client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        redis_client.ping()
        redis_client.close()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="A required backend dependency is unavailable") from exc
    return {"status": "ready", "checks": {"database": "ok", "redis": "ok"}}


@app.post("/v1/projects", response_model=ProjectOut, dependencies=[Depends(require_api_key)])
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = Project(name=payload.name.strip())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@app.get("/v1/projects", response_model=list[ProjectOut], dependencies=[Depends(require_api_key)])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.created_at.desc()).all()


@app.patch(
    "/v1/projects/{project_id}",
    response_model=ProjectOut,
    dependencies=[Depends(require_api_key)],
)
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    project.name = payload.name
    db.commit()
    db.refresh(project)
    return project


@app.delete("/v1/projects/{project_id}", dependencies=[Depends(require_api_key)])
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")

    active_job = db.query(Job.id).filter(
        Job.project_id == project_id,
        Job.status.notin_(["completed", "failed", "cancelled"]),
    ).first()
    if active_job:
        raise HTTPException(409, "Project has active audio jobs; wait for them to finish before deleting it")

    try:
        storage.delete_project(project_id)
    except Exception as exc:
        raise HTTPException(503, "Project files could not be removed from storage") from exc

    db.query(MixPlan).filter_by(project_id=project_id).delete(synchronize_session=False)
    db.query(Job).filter_by(project_id=project_id).delete(synchronize_session=False)
    db.query(Asset).filter_by(project_id=project_id).delete(synchronize_session=False)
    db.delete(project)
    db.commit()
    return {"deleted": True, "project_id": project_id}


@app.post(
    "/v1/projects/{project_id}/assets/upload-intents",
    dependencies=[Depends(require_api_key)],
)
def create_upload_intent(project_id: str, payload: UploadIntentCreate, db: Session = Depends(get_db)):
    """Create a short-lived, object-scoped R2 PUT URL."""
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    if not storage.is_remote:
        raise HTTPException(409, "Direct uploads require S3-compatible object storage")
    suffix = Path(payload.filename).suffix.lower()
    if suffix not in {".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus"}:
        raise HTTPException(415, "Unsupported audio extension")
    if settings.max_upload_mb <= 0 or payload.size_bytes > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Upload exceeds configured size limit")
    if not 30 <= settings.object_storage_presign_expires_seconds <= 900:
        raise HTTPException(500, "Presigned upload expiry must be between 30 and 900 seconds")
    upload_id = str(uuid.uuid4())
    stored_name = f"incoming/{upload_id}{suffix}"
    content_type = AUDIO_CONTENT_TYPES[suffix]
    try:
        upload_url = storage.create_presigned_upload_url(project_id, stored_name, content_type, payload.size_bytes)
    except Exception as exc:
        raise HTTPException(503, "Object storage could not create an upload URL") from exc
    return {"upload_id": upload_id, "upload_url": upload_url,
            "headers": {"Content-Type": content_type},
            "expires_in": settings.object_storage_presign_expires_seconds}


@app.post(
    "/v1/projects/{project_id}/assets/finalize",
    response_model=AssetOut,
    dependencies=[Depends(require_api_key)],
)
def finalize_direct_upload(project_id: str, payload: UploadFinalize, db: Session = Depends(get_db)):
    """Verify, inspect, and register an object uploaded directly to private R2."""
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    if not storage.is_remote:
        raise HTTPException(409, "Direct uploads require S3-compatible object storage")
    try:
        upload_id = str(uuid.UUID(payload.upload_id))
    except ValueError as exc:
        raise HTTPException(400, "Invalid upload identifier") from exc
    suffix = Path(payload.filename).suffix.lower()
    if suffix not in {".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus"}:
        raise HTTPException(415, "Unsupported audio extension")
    incoming_name = f"incoming/{upload_id}{suffix}"
    stored_name = f"original/{upload_id}{suffix}"
    try:
        size = storage.object_size(project_id, incoming_name)
    except Exception as exc:
        raise HTTPException(404, "Uploaded object was not found or is unavailable") from exc
    if size != payload.size_bytes or size > settings.max_upload_mb * 1024 * 1024:
        storage.delete(project_id, incoming_name)
        raise HTTPException(413 if size > settings.max_upload_mb * 1024 * 1024 else 400, "Uploaded size does not match the declared size or exceeds the configured limit")
    target = None
    try:
        with tempfile.NamedTemporaryFile(prefix="soniq-finalize-", suffix=suffix, delete=False) as temp:
            target = Path(temp.name)
        storage.download_to_path(project_id, incoming_name, target)
        try:
            inspect_audio(target, settings.max_audio_duration_seconds)
        except AudioValidationError as exc:
            storage.delete(project_id, incoming_name)
            message = str(exc)
            status_code = 413 if "exceeds configured duration limit" in message else 415
            raise HTTPException(status_code, message) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Uploaded object could not be validated") from exc
    finally:
        if target is not None:
            target.unlink(missing_ok=True)
    storage.promote_object(project_id, incoming_name, stored_name)
    asset = Asset(project_id=project_id, filename=Path(payload.filename).name[:255],
                  stored_name=stored_name, content_type=AUDIO_CONTENT_TYPES[suffix],
                  size_bytes=size)
    try:
        db.add(asset)
        db.commit()
        db.refresh(asset)
    except Exception:
        db.rollback()
        storage.delete(project_id, stored_name)
        raise
    return asset

@app.post(
    "/v1/projects/{project_id}/assets",
    response_model=AssetOut,
    dependencies=[Depends(require_api_key)],
)
async def upload_asset(
    project_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)
):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus"}:
        raise HTTPException(415, "Unsupported audio extension")

    if settings.max_upload_mb <= 0 or settings.max_audio_duration_seconds <= 0:
        raise HTTPException(500, "Upload limits are not configured correctly")

    import tempfile
    stored = str(uuid.uuid4()) + suffix
    size = 0
    target = None
    try:
        with tempfile.NamedTemporaryFile(prefix="soniq-upload-", suffix=suffix, delete=False) as temp:
            target = Path(temp.name)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_mb * 1024 * 1024:
                    raise HTTPException(413, "Upload exceeds configured size limit")
                temp.write(chunk)
        if size == 0:
            raise HTTPException(400, "Uploaded file is empty")
        try:
            inspect_audio(target, settings.max_audio_duration_seconds)
        except AudioValidationError as exc:
            message = str(exc)
            status_code = 413 if "exceeds configured duration limit" in message else 415
            raise HTTPException(status_code, message) from exc
        storage.put_file(target, project_id, stored)
    except Exception:
        if target is not None:
            target.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
        if target is not None:
            target.unlink(missing_ok=True)

    asset = Asset(
        project_id=project_id,
        filename=Path(file.filename or stored).name[:255],
        stored_name=stored,
        content_type=AUDIO_CONTENT_TYPES[suffix],
        size_bytes=size,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@app.get(
    "/v1/projects/{project_id}/assets",
    response_model=list[AssetOut],
    dependencies=[Depends(require_api_key)],
)
def list_assets(project_id: str, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    return db.query(Asset).filter_by(project_id=project_id).order_by(Asset.created_at.desc()).all()


@app.get(
    "/v1/projects/{project_id}/assets/{asset_id}/content",
    dependencies=[Depends(require_api_key)],
)
def get_asset_content(project_id: str, asset_id: str, db: Session = Depends(get_db)):
    """Serve an asset only when its resolved path remains inside its project folder."""
    asset = db.query(Asset).filter_by(id=asset_id, project_id=project_id).first()
    if not asset:
        raise HTTPException(404, "Asset not found in project")
    try:
        return StreamingResponse(
            storage.iter_file(project_id, asset.stored_name),
            media_type=asset.content_type,
            headers={"Content-Disposition": f'inline; filename="{asset.filename}"'},
        )
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Stored audio asset is unavailable")


@app.post(
    "/v1/projects/{project_id}/assets/{asset_id}/analyze",
    response_model=JobOut,
    dependencies=[Depends(require_api_key)],
)
def enqueue_analysis(project_id: str, asset_id: str, db: Session = Depends(get_db)):
    asset = db.query(Asset).filter_by(id=asset_id, project_id=project_id).first()
    if not asset:
        raise HTTPException(404, "Asset not found in project")
    job = Job(project_id=project_id, asset_id=asset_id, kind="audio_analysis", status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        analyze_asset.delay(job.id)
    except Exception as exc:
        job.status = "failed"
        job.error = "Queue unavailable: " + str(exc)[:400]
        db.commit()
        raise HTTPException(503, "Audio worker queue unavailable") from exc
    return job


@app.post(
    "/v1/projects/{project_id}/assets/{asset_id}/process",
    response_model=JobOut,
    dependencies=[Depends(require_api_key)],
)
def enqueue_processing(
    project_id: str,
    asset_id: str,
    payload: AudioProcessRequest,
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter_by(id=asset_id, project_id=project_id).first()
    if not asset:
        raise HTTPException(404, "Asset not found in project")
    job = Job(
        project_id=project_id,
        asset_id=asset_id,
        kind="audio_processing",
        status="queued",
        result_json=payload.model_dump_json(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        process_asset.delay(job.id)
    except Exception as exc:
        job.status = "failed"
        job.error = "Processing queue unavailable: " + str(exc)[:400]
        db.commit()
        raise HTTPException(503, "Audio processing queue unavailable") from exc
    return job


@app.post(
    "/v1/projects/{project_id}/assets/{asset_id}/separate",
    response_model=JobOut,
    dependencies=[Depends(require_api_key)],
)
def enqueue_separation(project_id: str, asset_id: str, db: Session = Depends(get_db)):
    asset = db.query(Asset).filter_by(id=asset_id, project_id=project_id).first()
    if not asset:
        raise HTTPException(404, "Asset not found in project")
    job = Job(project_id=project_id, asset_id=asset_id, kind="source_separation", status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        separate_asset.apply_async(args=[job.id], queue="separation")
    except Exception as exc:
        job.status = "failed"
        job.error = "Separation queue unavailable: " + str(exc)[:400]
        db.commit()
        raise HTTPException(503, "Separation worker queue unavailable") from exc
    return job



@app.post(
    "/v1/projects/{project_id}/mixdowns",
    response_model=JobOut,
    dependencies=[Depends(require_api_key)],
)
def enqueue_mixdown(project_id: str, payload: AudioMixRequest, db: Session = Depends(get_db)):
    _validate_project_mix_assets(project_id, payload, db)
    source = db.get(Asset, payload.source_asset_id)
    job = Job(
        project_id=project_id,
        asset_id=source.id,
        kind="audio_mixdown",
        status="queued",
        result_json=payload.model_dump_json(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        mixdown_assets.delay(job.id)
    except Exception as exc:
        job.status = "failed"
        job.error = "Mixdown queue unavailable: " + str(exc)[:400]
        db.commit()
        raise HTTPException(503, "Mixdown worker queue unavailable") from exc
    return job


def _validate_project_mix_assets(project_id: str, payload: AudioMixRequest, db: Session) -> None:
    source = db.query(Asset).filter_by(
        id=payload.source_asset_id, project_id=project_id
    ).first()
    if not source:
        raise HTTPException(404, "Source asset not found in project")
    stem_ids = [stem.asset_id for stem in payload.stems]
    found = db.query(Asset).filter(
        Asset.project_id == project_id, Asset.id.in_(stem_ids)
    ).all()
    if len(found) != len(stem_ids):
        raise HTTPException(404, "One or more stem assets were not found in project")


def _mix_plan_response(plan: MixPlan) -> dict:
    settings_payload = json.loads(plan.settings_json)
    return {
        "id": plan.id,
        "project_id": plan.project_id,
        "name": plan.name,
        **settings_payload,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
    }


@app.get(
    "/v1/projects/{project_id}/mix-plans",
    response_model=list[MixPlanOut],
    dependencies=[Depends(require_api_key)],
)
def list_mix_plans(project_id: str, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    plans = db.query(MixPlan).filter_by(project_id=project_id).order_by(MixPlan.updated_at.desc()).all()
    return [_mix_plan_response(plan) for plan in plans]


@app.post(
    "/v1/projects/{project_id}/mix-plans",
    response_model=MixPlanOut,
    dependencies=[Depends(require_api_key)],
)
def create_mix_plan(project_id: str, payload: MixPlanCreate, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    _validate_project_mix_assets(project_id, payload, db)
    settings_payload = payload.model_dump(exclude={"name"})
    plan = MixPlan(
        project_id=project_id,
        name=payload.name,
        source_asset_id=payload.source_asset_id,
        settings_json=json.dumps(settings_payload, ensure_ascii=False),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _mix_plan_response(plan)


@app.put(
    "/v1/projects/{project_id}/mix-plans/{plan_id}",
    response_model=MixPlanOut,
    dependencies=[Depends(require_api_key)],
)
def update_mix_plan(project_id: str, plan_id: str, payload: MixPlanCreate, db: Session = Depends(get_db)):
    plan = db.query(MixPlan).filter_by(id=plan_id, project_id=project_id).first()
    if not plan:
        raise HTTPException(404, "Mix plan not found")
    _validate_project_mix_assets(project_id, payload, db)
    settings_payload = payload.model_dump(exclude={"name"})
    plan.name = payload.name
    plan.source_asset_id = payload.source_asset_id
    plan.settings_json = json.dumps(settings_payload, ensure_ascii=False)
    db.commit()
    db.refresh(plan)
    return _mix_plan_response(plan)


@app.delete(
    "/v1/projects/{project_id}/mix-plans/{plan_id}",
    dependencies=[Depends(require_api_key)],
)
def delete_mix_plan(project_id: str, plan_id: str, db: Session = Depends(get_db)):
    plan = db.query(MixPlan).filter_by(id=plan_id, project_id=project_id).first()
    if not plan:
        raise HTTPException(404, "Mix plan not found")
    db.delete(plan)
    db.commit()
    return {"deleted": True, "plan_id": plan_id}


@app.get(
    "/v1/projects/{project_id}/jobs",
    response_model=list[JobOut],
    dependencies=[Depends(require_api_key)],
)
def list_project_jobs(project_id: str, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    return db.query(Job).filter_by(project_id=project_id).order_by(Job.created_at.desc()).limit(100).all()


@app.get("/v1/jobs/{job_id}", response_model=JobOut, dependencies=[Depends(require_api_key)])
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job
