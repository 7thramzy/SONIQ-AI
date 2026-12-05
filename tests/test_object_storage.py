from pathlib import Path
import pytest

from app import storage as storage_module
from app.storage import ObjectStorage, _safe_key


def test_safe_key_rejects_traversal():
    with pytest.raises(ValueError):
        _safe_key("project-1", "../outside.wav")
    with pytest.raises(ValueError):
        _safe_key("../project", "audio.wav")


def test_local_storage_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "local")
    monkeypatch.setattr(storage_module.settings, "storage_dir", str(tmp_path / "objects"))
    adapter = ObjectStorage()
    source = tmp_path / "upload.wav"
    source.write_bytes(b"audio-data")

    adapter.put_file(source, "project-1", "original/audio.wav")
    downloaded = tmp_path / "worker" / "audio.wav"
    adapter.download_to_path("project-1", "original/audio.wav", downloaded)

    assert downloaded.read_bytes() == b"audio-data"
    assert b"".join(adapter.iter_file("project-1", "original/audio.wav", 3)) == b"audio-data"


def test_s3_adapter_upload_download_and_stream(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "s3")
    monkeypatch.setattr(storage_module.settings, "object_storage_endpoint_url", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setattr(storage_module.settings, "object_storage_bucket", "soniq-private")
    monkeypatch.setattr(storage_module.settings, "object_storage_access_key_id", "test-access")
    monkeypatch.setattr(storage_module.settings, "object_storage_secret_access_key", "test-secret")
    monkeypatch.setattr(storage_module.settings, "object_storage_region", "auto")

    adapter = ObjectStorage()
    class FakeBody:
        def __init__(self, data): self.data = data
        def read(self, size=-1):
            chunk, self.data = self.data[:size], self.data[size:]
            return chunk
        def close(self): pass
    class FakeS3:
        def __init__(self): self.objects = {}
        def upload_file(self, filename, bucket, key):
            self.objects[(bucket, key)] = Path(filename).read_bytes()
        def download_file(self, bucket, key, filename):
            Path(filename).write_bytes(self.objects[(bucket, key)])
        def get_object(self, Bucket, Key):
            return {"Body": FakeBody(self.objects[(Bucket, Key)])}
    fake = FakeS3()
    adapter._client = fake
    source = tmp_path / "source.wav"
    source.write_bytes(b"r2-audio")
    adapter.put_file(source, "project-2", "processed/result.wav")
    destination = tmp_path / "worker" / "result.wav"
    adapter.download_to_path("project-2", "processed/result.wav", destination)

    assert destination.read_bytes() == b"r2-audio"
    assert b"".join(adapter.iter_file("project-2", "processed/result.wav", 2)) == b"r2-audio"


def test_presigned_upload_is_scoped_to_object_and_content_type(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "s3")
    monkeypatch.setattr(storage_module.settings, "object_storage_endpoint_url", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setattr(storage_module.settings, "object_storage_bucket", "soniq-private")
    monkeypatch.setattr(storage_module.settings, "object_storage_access_key_id", "test-access")
    monkeypatch.setattr(storage_module.settings, "object_storage_secret_access_key", "test-secret")
    monkeypatch.setattr(storage_module.settings, "object_storage_region", "auto")
    monkeypatch.setattr(storage_module.settings, "object_storage_presign_expires_seconds", 300)

    adapter = ObjectStorage()
    calls = {}
    class FakeS3:
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            calls.update(operation=operation, params=Params, expires=ExpiresIn)
            return "https://private-bucket.example/signed"
        def head_object(self, Bucket, Key):
            calls.update(head_bucket=Bucket, head_key=Key)
            return {"ContentLength": 1234}
    adapter._client = FakeS3()

    url = adapter.create_presigned_upload_url("project-3", "incoming/abc.wav", "audio/wav", 1234)
    assert url.endswith("/signed")
    assert calls["operation"] == "put_object"
    assert calls["params"]["Key"] == "project-3/incoming/abc.wav"
    assert calls["params"]["ContentType"] == "audio/wav"
    assert calls["params"]["ContentLength"] == 1234
    assert calls["expires"] == 300
    assert adapter.object_size("project-3", "uploads/abc.wav") == 1234


def test_delete_project_removes_local_project_tree_and_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "local")
    monkeypatch.setattr(storage_module.settings, "storage_dir", str(tmp_path / "objects"))
    adapter = ObjectStorage()
    project_dir = tmp_path / "objects" / "project-5"
    nested = project_dir / "processed" / "job-1"
    nested.mkdir(parents=True)
    (nested / "result.wav").write_bytes(b"audio")
    assert adapter.delete_project("project-5") == 0
    assert not project_dir.exists()
    with pytest.raises(ValueError):
        adapter.delete_project("../outside")


def test_delete_project_removes_all_remote_prefix_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "s3")
    monkeypatch.setattr(storage_module.settings, "object_storage_endpoint_url", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setattr(storage_module.settings, "object_storage_bucket", "soniq-private")
    monkeypatch.setattr(storage_module.settings, "object_storage_access_key_id", "test-access")
    monkeypatch.setattr(storage_module.settings, "object_storage_secret_access_key", "test-secret")
    monkeypatch.setattr(storage_module.settings, "object_storage_region", "auto")
    adapter = ObjectStorage()
    class FakeS3:
        def __init__(self):
            self.deleted = []
            self.list_requests = []
        def list_objects_v2(self, **kwargs):
            self.list_requests.append(kwargs)
            if kwargs.get("ContinuationToken") is None:
                return {
                    "Contents": [{"Key": "project-6/a.wav"}, {"Key": "project-6/b.wav"}],
                    "IsTruncated": True,
                    "NextContinuationToken": "next-page",
                }
            return {"Contents": [{"Key": "project-6/c.wav"}], "IsTruncated": False}
        def delete_objects(self, **kwargs):
            self.deleted.extend(item["Key"] for item in kwargs["Delete"]["Objects"])
            return {}
    fake = FakeS3()
    adapter._client = fake
    assert adapter.delete_project("project-6") == 3
    assert fake.deleted == ["project-6/a.wav", "project-6/b.wav", "project-6/c.wav"]
    assert fake.list_requests[0]["Prefix"] == "project-6/"
    assert fake.list_requests[1]["ContinuationToken"] == "next-page"


def test_promote_moves_presigned_object_to_immutable_key(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module.settings, "object_storage_backend", "s3")
    monkeypatch.setattr(storage_module.settings, "object_storage_endpoint_url", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setattr(storage_module.settings, "object_storage_bucket", "soniq-private")
    monkeypatch.setattr(storage_module.settings, "object_storage_access_key_id", "test-access")
    monkeypatch.setattr(storage_module.settings, "object_storage_secret_access_key", "test-secret")
    monkeypatch.setattr(storage_module.settings, "object_storage_region", "auto")
    adapter = ObjectStorage()
    class FakeS3:
        def __init__(self): self.calls = []
        def copy_object(self, **kwargs): self.calls.append(("copy", kwargs))
        def delete_object(self, **kwargs): self.calls.append(("delete", kwargs))
    fake = FakeS3()
    adapter._client = fake
    adapter.promote_object("project-4", "incoming/id.wav", "original/id.wav")
    assert fake.calls[0][0] == "copy"
    assert fake.calls[0][1]["CopySource"]["Key"] == "project-4/incoming/id.wav"
    assert fake.calls[0][1]["Key"] == "project-4/original/id.wav"
    assert fake.calls[1][0] == "delete"
