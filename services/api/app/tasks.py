import json
import subprocess
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf
from celery import Celery
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import Job, Asset
from audio_core import (
    AudioProcessingSettings,
    LibrosaAudioAnalyzer,
    process_audio_array,
)
from audio_core.separation import AudioSeparatorAdapter

celery = Celery('soniq', broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(
    task_track_started=True,
    task_serializer='json',
    result_serializer='json',
    accept_content=['json'],
    task_time_limit=3600,
    task_soft_time_limit=3500,
    task_routes={
        'soniq.separate_asset': {'queue': 'separation'},
    },
)


def _asset_path(asset: Asset) -> Path:
    root = Path(settings.storage_dir).resolve()
    path = (root / asset.project_id / asset.stored_name).resolve()
    if root / asset.project_id not in path.parents:
        raise ValueError("Asset path escaped project storage")
    return path


@celery.task(name='soniq.analyze_asset')
def analyze_asset(job_id: str):
    db: Session = SessionLocal()
    job = None
    try:
        job = db.get(Job, job_id)
        if not job:
            return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset:
            raise ValueError('Asset record not found')
        job.status = 'processing'
        db.commit()
        path = _asset_path(asset)
        cmd = ['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]
        completed = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
        probe = json.loads(completed.stdout)
        streams = [s for s in probe.get('streams', []) if s.get('codec_type') == 'audio']
        if not streams:
            raise ValueError('No audio stream found')
        fmt = probe.get('format', {})
        duration = float(fmt.get('duration', 0) or 0)
        if duration > settings.max_audio_duration_seconds:
            raise ValueError('Audio exceeds configured duration limit')
        features = LibrosaAudioAnalyzer().analyze(str(path)).to_dict()
        result = {
            'filename': asset.filename,
            'container': fmt.get('format_name'),
            'bit_rate': int(fmt.get('bit_rate', 0) or 0),
            'audio_streams': [
                {
                    'codec': s.get('codec_name'),
                    'sample_rate': int(s.get('sample_rate', 0) or 0),
                    'channels': s.get('channels'),
                    'channel_layout': s.get('channel_layout'),
                }
                for s in streams
            ],
            'analysis_stage': 'audio_core_v1',
            'features': features,
        }
        job.result_json = json.dumps(result, ensure_ascii=False)
        job.status = 'completed'
        db.commit()
        return result
    except Exception as exc:
        if job:
            job.status = 'failed'
            job.error = str(exc)[:1000]
            db.commit()
        raise
    finally:
        db.close()


@celery.task(name='soniq.process_asset')
def process_asset(job_id: str):
    """Render a new WAV asset; the uploaded source is never overwritten."""
    db: Session = SessionLocal()
    job = None
    output_path: Path | None = None
    try:
        job = db.get(Job, job_id)
        if not job:
            return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset:
            raise ValueError('Asset record not found')
        if job.kind != 'audio_processing':
            raise ValueError('Job is not an audio-processing job')
        raw_settings = json.loads(job.result_json or '{}')
        config = AudioProcessingSettings(**raw_settings)
        job.status = 'processing'
        db.commit()

        source_path = _asset_path(asset)
        audio, sample_rate = sf.read(source_path, dtype='float64', always_2d=True)
        if audio.shape[1] not in (1, 2):
            raise ValueError('Processing currently supports mono or stereo audio')
        processed = process_audio_array(audio.T, int(sample_rate), config).T
        if not np.all(np.isfinite(processed)):
            raise ValueError('DSP output contains non-finite samples')

        project_root = (Path(settings.storage_dir) / asset.project_id).resolve()
        output_dir = (project_root / 'processed' / job.id).resolve()
        if project_root not in output_dir.parents:
            raise ValueError('Processing output escaped project storage')
        output_dir.mkdir(parents=True, exist_ok=False)
        output_path = output_dir / f'{uuid.uuid4().hex}.wav'
        sf.write(output_path, processed, int(sample_rate), format='WAV', subtype='PCM_24')

        relative = output_path.relative_to(project_root).as_posix()
        rendered = Asset(
            project_id=asset.project_id,
            filename=f'{Path(asset.filename).stem[:180]}_processed.wav',
            stored_name=relative,
            content_type='audio/wav',
            size_bytes=output_path.stat().st_size,
        )
        db.add(rendered)
        db.flush()  # Materialize the generated asset ID before recording job provenance.
        payload = {
            'source_asset_id': asset.id,
            'output_asset_id': rendered.id,
            'output_filename': rendered.filename,
            'stored_name': relative,
            'sample_rate': int(sample_rate),
            'channels': int(processed.shape[1]),
            'duration_seconds': round(len(processed) / sample_rate, 6),
            'format': 'WAV PCM_24',
            'settings': raw_settings,
            'non_destructive': True,
        }
        job.result_json = json.dumps(payload, ensure_ascii=False)
        job.status = 'completed'
        db.commit()
        return payload
    except Exception as exc:
        db.rollback()
        if output_path is not None:
            output_path.unlink(missing_ok=True)
            try:
                output_path.parent.rmdir()
            except OSError:
                pass
        if job:
            job = db.get(Job, job_id)
            if job:
                job.status = 'failed'
                job.error = str(exc)[:1000]
                db.commit()
        raise
    finally:
        db.close()


@celery.task(name='soniq.separate_asset')
def separate_asset(job_id: str):
    db: Session = SessionLocal()
    job = None
    try:
        job = db.get(Job, job_id)
        if not job:
            return {'error': 'job_not_found'}
        asset = db.get(Asset, job.asset_id)
        if not asset:
            raise ValueError('Asset record not found')
        job.status = 'processing'
        db.commit()
        source = _asset_path(asset)
        project_root = (Path(settings.storage_dir) / asset.project_id).resolve()
        output_dir = (project_root / 'separated' / job.id).resolve()
        if project_root not in output_dir.parents:
            raise ValueError("Separation output escaped project storage")
        result = AudioSeparatorAdapter().separate(
            str(source), str(output_dir),
            settings.separation_model, settings.separation_model_dir,
        )
        stems = []
        for output in result.output_files:
            output_path = Path(output).resolve()
            relative = output_path.relative_to(project_root)
            stem_asset = Asset(
                project_id=asset.project_id,
                filename=output_path.name[:255],
                stored_name=relative.as_posix(),
                content_type='audio/wav',
                size_bytes=output_path.stat().st_size,
            )
            db.add(stem_asset)
            db.flush()  # Capture the durable asset ID for the studio's stem mixer.
            stems.append({
                'asset_id': stem_asset.id,
                'filename': stem_asset.filename,
                'stored_name': stem_asset.stored_name,
                'size_bytes': stem_asset.size_bytes,
            })
        payload = {
            'engine': result.engine,
            'model': result.model,
            'source_asset_id': asset.id,
            'stems': stems,
            'quality_note': 'Separation artifacts are model estimates; listen and review before use.',
        }
        job.result_json = json.dumps(payload, ensure_ascii=False)
        job.status = 'completed'
        db.commit()
        return payload
    except Exception as exc:
        if job:
            job.status = 'failed'
            job.error = str(exc)[:1000]
            db.commit()
        raise
    finally:
        db.close()
