import json, subprocess
from pathlib import Path
from celery import Celery
from sqlalchemy.orm import Session
from .config import settings
from .db import SessionLocal
from .models import Job, Asset
from audio_core import LibrosaAudioAnalyzer
from audio_core.separation import AudioSeparatorAdapter
celery = Celery('soniq', broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(task_track_started=True, task_serializer='json', result_serializer='json',
                   accept_content=['json'], task_time_limit=3600, task_soft_time_limit=3500,
                   task_routes={'soniq.separate_asset': {'queue': 'separation'}})

def _asset_path(asset: Asset) -> Path:
    root = Path(settings.storage_dir).resolve()
    path = (root / asset.project_id / asset.stored_name).resolve()
    if root not in path.parents:
        raise ValueError("Asset path escaped storage root")
    return path

@celery.task(name='soniq.analyze_asset')
def analyze_asset(job_id: str):
    db: Session = SessionLocal()
    job = None
    try:
        job = db.get(Job, job_id)
        if not job: return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset: raise ValueError('Asset record not found')
        job.status = 'processing'; db.commit()
        path = _asset_path(asset)
        cmd = ['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]
        completed = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
        probe = json.loads(completed.stdout)
        streams = [s for s in probe.get('streams', []) if s.get('codec_type') == 'audio']
        if not streams: raise ValueError('No audio stream found')
        fmt = probe.get('format', {}); duration = float(fmt.get('duration', 0) or 0)
        if duration > settings.max_audio_duration_seconds: raise ValueError('Audio exceeds configured duration limit')
        features = LibrosaAudioAnalyzer().analyze(str(path)).to_dict()
        result = {'filename': asset.filename, 'container': fmt.get('format_name'),
          'bit_rate': int(fmt.get('bit_rate', 0) or 0), 'audio_streams': [
          {'codec': s.get('codec_name'), 'sample_rate': int(s.get('sample_rate', 0) or 0),
           'channels': s.get('channels'), 'channel_layout': s.get('channel_layout')} for s in streams],
          'analysis_stage': 'audio_core_v1', 'features': features}
        job.result_json = json.dumps(result, ensure_ascii=False); job.status = 'completed'; db.commit()
        return result
    except Exception as exc:
        if job:
            job.status = 'failed'; job.error = str(exc)[:1000]; db.commit()
        raise
    finally: db.close()

@celery.task(name='soniq.separate_asset')
def separate_asset(job_id: str):
    db: Session = SessionLocal()
    job = None
    try:
        job = db.get(Job, job_id)
        if not job: return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset: raise ValueError('Asset record not found')
        job.status = 'processing'; db.commit()
        source = _asset_path(asset)
        project_root = (Path(settings.storage_dir) / asset.project_id).resolve()
        output_dir = (project_root / 'separated' / job.id).resolve()
        if project_root not in output_dir.parents:
            raise ValueError("Separation output escaped project storage")
        result = AudioSeparatorAdapter().separate(str(source), str(output_dir),
            settings.separation_model, settings.separation_model_dir)
        stems = []
        for output in result.output_files:
            output_path = Path(output).resolve()
            relative = output_path.relative_to(project_root)
            stem_asset = Asset(project_id=asset.project_id, filename=output_path.name[:255],
                stored_name=relative.as_posix(), content_type='audio/wav', size_bytes=output_path.stat().st_size)
            db.add(stem_asset)
            stems.append({'filename': stem_asset.filename, 'stored_name': stem_asset.stored_name,
                          'size_bytes': stem_asset.size_bytes})
        payload = {'engine': result.engine, 'model': result.model, 'source_asset_id': asset.id,
                   'stems': stems, 'quality_note': 'Separation artifacts are model estimates; listen and review before use.'}
        job.result_json = json.dumps(payload, ensure_ascii=False); job.status = 'completed'; db.commit()
        return payload
    except Exception as exc:
        if job:
            job.status = 'failed'; job.error = str(exc)[:1000]; db.commit()
        raise
    finally: db.close()
