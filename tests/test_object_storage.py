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
