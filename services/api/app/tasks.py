import json
import subprocess
import shutil
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf
from celery import Celery
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import Job, Asset
from .storage import storage
from audio_core import (
    AudioProcessingSettings,
    LibrosaAudioAnalyzer,
    process_audio_array,
    mix_audio_arrays,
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
    if storage.is_remote and not path.is_file():
        storage.download_to_path(asset.project_id, asset.stored_name, path)
    if not path.is_file():
        raise FileNotFoundError("Stored audio asset is unavailable")
    return path


def _persist_output(project_id: str, project_root: Path, output_path: Path) -> str:
    relative = output_path.resolve().relative_to(project_root.resolve()).as_posix()
    storage.put_file(output_path, project_id, relative)
    return relative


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

        relative = _persist_output(asset.project_id, project_root, output_path)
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



@celery.task(name='soniq.mixdown_assets')
def mixdown_assets(job_id: str):
    """Mix registered project stems into a new, provenance-linked WAV asset."""
    db: Session = SessionLocal()
    output_path: Path | None = None
    job = None
    try:
        job = db.get(Job, job_id)
        if not job:
            return {'error': 'job_not_found'}
        if job.kind != 'audio_mixdown':
            raise ValueError('Job is not an audio mixdown job')
        if job.status == 'completed' and job.result_json:
            return json.loads(job.result_json)

        source = db.get(Asset, job.asset_id)
        if not source or source.project_id != job.project_id:
            raise ValueError('Mix source asset not found in project')
        request = json.loads(job.result_json or '{}')
        stem_specs = request.get('stems') or []
        if len(stem_specs) < 2 or len(stem_specs) > 16:
            raise ValueError('A mix must contain between 2 and 16 stems')
        if len({item.get('asset_id') for item in stem_specs}) != len(stem_specs):
            raise ValueError('Duplicate stem asset IDs are not allowed')

        job.status = 'processing'
        db.commit()
        arrays = []
        gains = []
        sample_rate = None
        used_stem_ids = []
        for spec in stem_specs:
            if spec.get('muted'):
                continue
            stem = db.query(Asset).filter_by(
                id=spec.get('asset_id'), project_id=job.project_id
            ).first()
            if not stem or stem.id == source.id:
                raise ValueError('A selected stem is not available in this project')
            audio, rate = sf.read(_asset_path(stem), dtype='float64', always_2d=True)
            if sample_rate is None:
                sample_rate = int(rate)
            elif int(rate) != sample_rate:
                raise ValueError('All stems must use the same sample rate before mixing')
            arrays.append(audio.T)
            gains.append(float(spec.get('gain_db', 0.0)))
            used_stem_ids.append(stem.id)

        if len(arrays) < 1:
            raise ValueError('At least one audible stem is required')
        mixed = mix_audio_arrays(
            arrays, gains, request.get('peak_target_dbfs', -1.0)
        )
        if not np.all(np.isfinite(mixed)):
            raise ValueError('Mixdown contains non-finite samples')

        project_root = (Path(settings.storage_dir) / job.project_id).resolve()
        output_dir = (project_root / 'mixdowns' / job.id).resolve()
        if project_root not in output_dir.parents:
            raise ValueError('Mixdown output escaped project storage')
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / 'mixdown.wav'
        sf.write(output_path, mixed.T, sample_rate, format='WAV', subtype='PCM_24')

        relative = _persist_output(job.project_id, project_root, output_path)
        rendered = db.query(Asset).filter_by(
            project_id=job.project_id, stored_name=relative
        ).first()
        if rendered is None:
            rendered = Asset(
                project_id=job.project_id,
                filename=f'{Path(source.filename).stem[:170]}_mixdown.wav',
                stored_name=relative,
                content_type='audio/wav',
                size_bytes=output_path.stat().st_size,
            )
            db.add(rendered)
            db.flush()
        else:
            rendered.size_bytes = output_path.stat().st_size

        payload = {
            'source_asset_id': source.id,
            'stem_asset_ids': used_stem_ids,
            'output_asset_id': rendered.id,
            'output_filename': rendered.filename,
            'stored_name': relative,
            'sample_rate': sample_rate,
            'channels': int(mixed.shape[0]),
            'duration_seconds': round(mixed.shape[1] / sample_rate, 6),
            'format': 'WAV PCM_24',
            'peak_target_dbfs': request.get('peak_target_dbfs', -1.0),
            'settings': request,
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
    output_dir: Path | None = None
    project_root: Path | None = None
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
            if (
                output_path.parent != output_dir
                or not output_path.is_file()
                or output_path.stat().st_size == 0
            ):
                raise ValueError("Separator returned an invalid output artifact")
            relative = _persist_output(asset.project_id, project_root, output_path)
            stem_asset = Asset(
                project_id=asset.project_id,
                filename=output_path.name[:255],
                stored_name=relative,
                content_type='audio/wav',
                size_bytes=output_path.stat().st_size,
            )
            db.add(stem_asset)
            db.flush()
            stems.append({
                'asset_id': stem_asset.id,
                'filename': stem_asset.filename,
                'stored_name': stem_asset.stored_name,
                'size_bytes': stem_asset.size_bytes,
            })
        if not stems:
            raise ValueError("Separator produced no output stems")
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
        db.rollback()
        if output_dir is not None and project_root is not None and project_root in output_dir.parents:
            if output_dir.exists() and not output_dir.is_symlink():
                shutil.rmtree(output_dir, ignore_errors=True)
        if job:
            job = db.get(Job, job_id)
            if job:
                job.status = 'failed'
                job.error = str(exc)[:1000]
                db.commit()
        raise
    finally:
        db.close()
