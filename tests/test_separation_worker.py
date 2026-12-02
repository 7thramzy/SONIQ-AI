import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import tasks
from app.db import Base
from app.models import Asset, Job, Project
from audio_core.separation import SeparationResult


def test_separate_asset_registers_stem_asset_ids(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    project_id = "separation-project"
    project_dir = storage / project_id
    project_dir.mkdir(parents=True)
    source_path = project_dir / "source.wav"
    source_path.write_bytes(b"source fixture")

    engine = create_engine(f"sqlite:///{tmp_path / 'separation.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    monkeypatch.setattr(tasks.settings, "storage_dir", str(storage))

    class FakeSeparator:
        def separate(self, input_path, output_dir, model, model_dir):
            destination = project_dir / "separated"
            job_folder = destination / current_job_id[0]
            job_folder.mkdir(parents=True, exist_ok=True)
            generated = job_folder / "vocals.wav"
            generated.write_bytes(b"stem fixture")
            return SeparationResult(
                engine="fake-separator",
                model=model,
                output_files=[str(generated)],
            )

    current_job_id = [None]
    monkeypatch.setattr(tasks, "AudioSeparatorAdapter", FakeSeparator)
    monkeypatch.setattr(tasks.settings, "separation_model", "test-model")
    monkeypatch.setattr(tasks.settings, "separation_model_dir", str(tmp_path / "models"))

    with factory() as db:
        project = Project(id=project_id, name="Separation test")
        db.add(project)
        db.flush()
        source = Asset(
            project_id=project_id,
            filename="source.wav",
            stored_name="source.wav",
            content_type="audio/wav",
            size_bytes=source_path.stat().st_size,
        )
        db.add(source)
        db.flush()
        job = Job(
            project_id=project_id,
            asset_id=source.id,
            kind="source_separation",
            status="queued",
        )
        db.add(job)
        db.commit()
        current_job_id[0] = job.id
        job_id = job.id

    result = tasks.separate_asset.run(job_id)

    with factory() as db:
        completed = db.get(Job, job_id)
        assert completed.status == "completed"
        payload = json.loads(completed.result_json)
        assert payload["source_asset_id"]
        assert len(payload["stems"]) == 1
        stem_payload = payload["stems"][0]
        assert stem_payload["asset_id"]
        stem_asset = db.get(Asset, stem_payload["asset_id"])
        assert stem_asset is not None
        assert stem_asset.filename == "vocals.wav"
        assert stem_asset.stored_name == f"separated/{job_id}/vocals.wav"
        assert (project_dir / stem_asset.stored_name).is_file()

    engine.dispose()


def test_separate_asset_cleans_partial_outputs_when_separator_returns_no_stems(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    project_id = "separation-failure-project"
    project_dir = storage / project_id
    project_dir.mkdir(parents=True)
    source_path = project_dir / "source.wav"
    source_path.write_bytes(b"source fixture")

    engine = create_engine(f"sqlite:///{tmp_path / 'separation-failure.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    monkeypatch.setattr(tasks.settings, "storage_dir", str(storage))

    class EmptySeparator:
        def separate(self, input_path, output_dir, model, model_dir):
            destination = project_dir / "separated" / current_job_id[0]
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "partial.wav").write_bytes(b"partial output")
            return SeparationResult(
                engine="fake-separator",
                model=model,
                output_files=[],
            )

    current_job_id = [None]
    monkeypatch.setattr(tasks, "AudioSeparatorAdapter", EmptySeparator)
    monkeypatch.setattr(tasks.settings, "separation_model", "test-model")
    monkeypatch.setattr(tasks.settings, "separation_model_dir", str(tmp_path / "models"))

    with factory() as db:
        project = Project(id=project_id, name="Separation failure test")
        db.add(project)
        db.flush()
        source = Asset(
            project_id=project_id,
            filename="source.wav",
            stored_name="source.wav",
            content_type="audio/wav",
            size_bytes=source_path.stat().st_size,
        )
        db.add(source)
        db.flush()
        job = Job(
            project_id=project_id,
            asset_id=source.id,
            kind="source_separation",
            status="queued",
        )
        db.add(job)
        db.commit()
        current_job_id[0] = job.id
        job_id = job.id

    import pytest
    with pytest.raises(ValueError, match="no output stems"):
        tasks.separate_asset.run(job_id)

    with factory() as db:
        failed = db.get(Job, job_id)
        assert failed.status == "failed"
        assert "no output stems" in failed.error

    assert not (project_dir / "separated" / job_id).exists()
    engine.dispose()
