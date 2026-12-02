import json, os, subprocess
from celery import Celery
from sqlalchemy.orm import Session
from .config import settings
from .db import SessionLocal
from .models import Job, Asset
from audio_core import LibrosaAudioAnalyzer
celery = Celery('soniq', broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(task_track_started=True, task_serializer='json', result_serializer='json', accept_content=['json'])

@celery.task(name='soniq.analyze_asset')
def analyze_asset(job_id: str):
    db: Session = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job: return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset: raise ValueError('Asset record not found')
        job.status = 'processing'; db.commit()
        path = os.path.join(settings.storage_dir, asset.project_id, asset.stored_name)
        cmd = ['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', path]
        completed = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
        probe = json.loads(completed.stdout)
        streams = [s for s in probe.get('streams', []) if s.get('codec_type') == 'audio']
        if not streams: raise ValueError('No audio stream found')
        fmt = probe.get('format', {}); duration = float(fmt.get('duration', 0) or 0)
        if duration > settings.max_audio_duration_seconds: raise ValueError('Audio exceeds configured duration limit')
        features = LibrosaAudioAnalyzer().analyze(path).to_dict()
        result = {'filename': asset.filename, 'container': fmt.get('format_name'),
          'bit_rate': int(fmt.get('bit_rate', 0) or 0), 'audio_streams': [
          {'codec': s.get('codec_name'), 'sample_rate': int(s.get('sample_rate', 0) or 0),
           'channels': s.get('channels'), 'channel_layout': s.get('channel_layout')} for s in streams],
          'analysis_stage': 'audio_core_v1', 'features': features}
        job.result_json = json.dumps(result, ensure_ascii=False); job.status = 'completed'; db.commit()
        return result
    except Exception as exc:
        if 'job' in locals() and job:
            job.status = 'failed'; job.error = str(exc)[:1000]; db.commit()
        raise
    finally: db.close()
