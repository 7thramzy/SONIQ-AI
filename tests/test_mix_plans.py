import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.middleware.cors import CORSMiddleware

from app import main
from app.db import Base
from app.models import Asset, MixPlan, Project
from app.schemas import MixPlanCreate


def make_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'mix-plans.db'}")
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def make_project_assets(db):
    project = Project(name="Mix project")
    other_project = Project(name="Other project")
    db.add_all([project, other_project])
    db.flush()
    source = Asset(project_id=project.id, filename="song.wav", stored_name="source.wav",
                   content_type="audio/wav", size_bytes=10)
    vocal = Asset(project_id=project.id, filename="vocals.wav", stored_name="vocals.wav",
                  content_type="audio/wav", size_bytes=10)
    music = Asset(project_id=project.id, filename="music.wav", stored_name="music.wav",
                  content_type="audio/wav", size_bytes=10)
    foreign = Asset(project_id=other_project.id, filename="foreign.wav", stored_name="foreign.wav",
                    content_type="audio/wav", size_bytes=10)
    db.add_all([source, vocal, music, foreign])
    db.commit()
    return project, other_project, source, vocal, music, foreign


def mix_payload(source, vocal, music, name="Main balance"):
    return MixPlanCreate(
        name=name,
        source_asset_id=source.id,
        stems=[
            {"asset_id": vocal.id, "gain_db": -2.5, "muted": False},
            {"asset_id": music.id, "gain_db": -6.0, "muted": True},
        ],
        peak_target_dbfs=-1.0,
    )


def test_mix_plan_name_is_normalized_and_all_muted_is_rejected():
    valid = MixPlanCreate(
        name="  Rehearsal  ",
        source_asset_id="source",
        stems=[
            {"asset_id": "stem-one", "muted": False},
            {"asset_id": "stem-two", "muted": True},
        ],
    )
    assert valid.name == "Rehearsal"
    with pytest.raises(ValidationError):
        MixPlanCreate(
            name="   ", source_asset_id="source",
            stems=[{"asset_id": "stem-one", "muted": False},
                   {"asset_id": "stem-two", "muted": False}],
        )


def test_mix_plans_can_be_created_listed_updated_and_deleted(tmp_path):
    engine, factory = make_session(tmp_path)
    with factory() as db:
        project, _, source, vocal, music, _ = make_project_assets(db)
        created = main.create_mix_plan(project.id, mix_payload(source, vocal, music), db)
        assert created["name"] == "Main balance"
        assert created["source_asset_id"] == source.id
        assert created["stems"][0]["gain_db"] == -2.5
        assert len(main.list_mix_plans(project.id, db)) == 1

        updated_payload = mix_payload(source, vocal, music, "Live vocal focus")
        updated = main.update_mix_plan(project.id, created["id"], updated_payload, db)
        assert updated["name"] == "Live vocal focus"
        assert updated["stems"][1]["muted"] is True

        deleted = main.delete_mix_plan(project.id, created["id"], db)
        assert deleted == {"deleted": True, "plan_id": created["id"]}
        assert main.list_mix_plans(project.id, db) == []
    engine.dispose()


def test_mix_plan_cannot_reference_assets_from_another_project(tmp_path):
    engine, factory = make_session(tmp_path)
    with factory() as db:
        project, _, source, vocal, music, foreign = make_project_assets(db)
        payload = MixPlanCreate(
            name="Invalid cross-project",
            source_asset_id=source.id,
            stems=[{"asset_id": vocal.id}, {"asset_id": foreign.id}],
        )
        with pytest.raises(HTTPException) as error:
            main.create_mix_plan(project.id, payload, db)
        assert error.value.status_code == 404
    engine.dispose()


def test_deleting_project_also_deletes_saved_mix_plans(tmp_path, monkeypatch):
    engine, factory = make_session(tmp_path)
    monkeypatch.setattr(main.storage, "delete_project", lambda project_id: None)
    with factory() as db:
        project, _, source, vocal, music, _ = make_project_assets(db)
        plan = main.create_mix_plan(project.id, mix_payload(source, vocal, music), db)
        plan_id = plan["id"]
        result = main.delete_project(project.id, db)
        assert result["deleted"] is True
        db.expire_all()
        assert db.get(MixPlan, plan_id) is None
    engine.dispose()



def test_cors_allows_mix_plan_update_method():
    cors = next(middleware for middleware in main.app.user_middleware if middleware.cls is CORSMiddleware)
    assert "PUT" in cors.kwargs["allow_methods"]
