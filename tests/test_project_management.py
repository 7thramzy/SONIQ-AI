import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.db import Base
from app.models import Asset, Job, Project
from app.schemas import ProjectCreate, ProjectUpdate


def make_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'projects.db'}")
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def test_project_names_are_trimmed_and_blank_names_are_rejected():
    assert ProjectCreate(name="  Studio One  ").name == "Studio One"
    assert ProjectUpdate(name="  New Name  ").name == "New Name"
    with pytest.raises(ValidationError):
        ProjectCreate(name="   ")


def test_project_can_be_renamed(tmp_path):
    engine, factory = make_session(tmp_path)
    with factory() as db:
        project = Project(name="Before")
        db.add(project)
        db.commit()
        updated = main.update_project(project.id, ProjectUpdate(name=" After "), db)
        assert updated.name == "After"
    engine.dispose()


def test_project_delete_is_blocked_while_audio_job_is_active(tmp_path, monkeypatch):
    engine, factory = make_session(tmp_path)
    delete_calls = []
    monkeypatch.setattr(main.storage, "delete_project", lambda project_id: delete_calls.append(project_id))
    with factory() as db:
        project = Project(name="Busy project")
        db.add(project)
        db.flush()
        asset = Asset(
            project_id=project.id, filename="source.wav", stored_name="source.wav",
            content_type="audio/wav", size_bytes=10,
        )
        db.add(asset)
        db.flush()
        db.add(Job(project_id=project.id, asset_id=asset.id, kind="audio_analysis", status="processing"))
        db.commit()
        with pytest.raises(HTTPException) as error:
            main.delete_project(project.id, db)
        assert error.value.status_code == 409
        assert db.get(Project, project.id) is not None
        assert delete_calls == []
    engine.dispose()


def test_completed_project_can_be_deleted_with_its_rows_and_storage(tmp_path, monkeypatch):
    engine, factory = make_session(tmp_path)
    deleted = []
    monkeypatch.setattr(main.storage, "delete_project", lambda project_id: deleted.append(project_id))
    with factory() as db:
        project = Project(name="Finished project")
        db.add(project)
        db.flush()
        asset = Asset(
            project_id=project.id, filename="source.wav", stored_name="source.wav",
            content_type="audio/wav", size_bytes=10,
        )
        db.add(asset)
        db.flush()
        job = Job(project_id=project.id, asset_id=asset.id, kind="audio_analysis", status="completed")
        db.add(job)
        db.commit()
        project_id, asset_id, job_id = project.id, asset.id, job.id

        result = main.delete_project(project_id, db)
        assert result == {"deleted": True, "project_id": project_id}
        # Bulk deletes bypass SQLAlchemy's identity map; expire cached rows before checking.
        db.expire_all()
        assert db.get(Project, project_id) is None
        assert db.get(Asset, asset_id) is None
        assert db.get(Job, job_id) is None
        assert deleted == [project_id]
    engine.dispose()
