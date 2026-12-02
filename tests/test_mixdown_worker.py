import json

import numpy as np
import soundfile as sf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import tasks
from app.db import Base
from app.models import Asset, Job, Project


def test_mixdown_worker_creates_new_wav_and_preserves_sources(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    project_id = "mix-project"
    project_dir = storage / project_id
    project_dir.mkdir(parents=True)
    sample_rate = 16000
    times = np.arange(sample_rate // 2, dtype=np.float64) / sample_rate
    vocals = 0.15 * np.sin(2 * np.pi * 220 * times)
    accompaniment = 0.12 * np.sin(2 * np.pi * 330 * times)
    sf.write(project_dir / "original.wav", vocals + accompaniment, sample_rate, subtype="PCM_16")
    sf.write(project_dir / "vocals.wav", vocals, sample_rate, subtype="PCM_16")
    sf.write(project_dir / "accompaniment.wav", accompaniment, sample_rate, subtype="PCM_16")
    vocals_bytes = (project_dir / "vocals.wav").read_bytes()
    accompaniment_bytes = (project_dir / "accompaniment.wav").read_bytes()

    engine = create_engine(f"sqlite:///{tmp_path / 'mix.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    monkeypatch.setattr(tasks.settings, "storage_dir", str(storage))

    with factory() as db:
        project = Project(id=project_id, name="Mix test")
        db.add(project)
        db.flush()
        source = Asset(
            project_id=project_id, filename="song.wav", stored_name="original.wav",
            content_type="audio/wav", size_bytes=(project_dir / "original.wav").stat().st_size,
        )
        db.add(source)
        db.flush()
        stem_a = Asset(
            project_id=project_id, filename="vocals.wav", stored_name="vocals.wav",
            content_type="audio/wav", size_bytes=(project_dir / "vocals.wav").stat().st_size,
        )
        stem_b = Asset(
            project_id=project_id, filename="accompaniment.wav", stored_name="accompaniment.wav",
            content_type="audio/wav", size_bytes=(project_dir / "accompaniment.wav").stat().st_size,
        )
        db.add_all([stem_a, stem_b])
        db.flush()
        payload = {
            "source_asset_id": source.id,
            "stems": [
                {"asset_id": stem_a.id, "gain_db": 0.0, "muted": False},
                {"asset_id": stem_b.id, "gain_db": -3.0, "muted": False},
            ],
            "peak_target_dbfs": -1.0,
        }
        job = Job(
            project_id=project_id, asset_id=source.id, kind="audio_mixdown",
            status="queued", result_json=json.dumps(payload),
        )
        db.add(job)
        db.commit()
        job_id = job.id
        source_id = source.id

    result = tasks.mixdown_assets.run(job_id)

    with factory() as db:
        completed = db.get(Job, job_id)
        rendered = db.get(Asset, result["output_asset_id"])
        assert completed.status == "completed"
        assert rendered is not None and rendered.id != source_id
        output_path = (project_dir / rendered.stored_name).resolve()
        assert project_dir.resolve() in output_path.parents
        mixed, rate = sf.read(output_path, dtype="float64", always_2d=True)
        assert rate == sample_rate
        assert mixed.shape == (sample_rate // 2, 1)
        assert np.max(np.abs(mixed)) <= 10 ** (-1 / 20) + 1e-4
        provenance = json.loads(completed.result_json)
        assert provenance["non_destructive"] is True
        assert len(provenance["stem_asset_ids"]) == 2

    assert (project_dir / "vocals.wav").read_bytes() == vocals_bytes
    assert (project_dir / "accompaniment.wav").read_bytes() == accompaniment_bytes
    engine.dispose()
