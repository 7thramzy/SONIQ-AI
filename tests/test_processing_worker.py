import hashlib
import json

import numpy as np
import soundfile as sf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import tasks
from app.db import Base
from app.models import Asset, Job, Project


def test_process_asset_creates_new_wav_and_preserves_source(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    project_id = "project-test"
    project_dir = storage / project_id
    project_dir.mkdir(parents=True)
    source_rel = "original.wav"
    source_path = project_dir / source_rel

    sample_rate = 16000
    times = np.arange(sample_rate, dtype=np.float64) / sample_rate
    original = (0.15 * np.sin(2 * np.pi * 220 * times)).astype(np.float64)
    sf.write(source_path, original, sample_rate, subtype="PCM_16")
    original_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()

    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    monkeypatch.setattr(tasks.settings, "storage_dir", str(storage))

    with factory() as db:
        project = Project(id=project_id, name="Render test")
        db.add(project)
        db.flush()
        asset = Asset(
            project_id=project_id,
            filename="original.wav",
            stored_name=source_rel,
            content_type="audio/wav",
            size_bytes=source_path.stat().st_size,
        )
        db.add(asset)
        db.flush()
        job = Job(
            project_id=project_id,
            asset_id=asset.id,
            kind="audio_processing",
            status="queued",
            result_json=json.dumps({
                "highpass_hz": None,
                "compressor_threshold_db": None,
                "compressor_ratio": 2.5,
                "attack_ms": 10,
                "release_ms": 100,
                "makeup_gain_db": 3,
                "peak_target_dbfs": -1,
            }),
        )
        db.add(job)
        db.commit()
        job_id = job.id
        source_asset_id = asset.id

    result = tasks.process_asset.run(job_id)

    with factory() as db:
        completed = db.get(Job, job_id)
        rendered = db.get(Asset, result["output_asset_id"])
        assert completed.status == "completed"
        assert rendered is not None
        assert rendered.id != source_asset_id
        output_path = (project_dir / rendered.stored_name).resolve()
        assert project_dir.resolve() in output_path.parents
        assert output_path.is_file()
        rendered_audio, rendered_rate = sf.read(output_path, dtype="float64")
        assert rendered_rate == sample_rate
        assert len(rendered_audio) == sample_rate
        assert np.max(np.abs(rendered_audio)) <= 10 ** (-1 / 20) + 1e-4
        assert completed.result_json
        assert json.loads(completed.result_json)["non_destructive"] is True

    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == original_hash
    engine.dispose()
