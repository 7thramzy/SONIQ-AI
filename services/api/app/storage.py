"""Private local or S3-compatible object storage (Cloudflare R2 supported)."""
from __future__ import annotations
from pathlib import Path, PurePosixPath
from typing import Iterator
import shutil
from .config import settings

def _safe_key(project_id: str, stored_name: str) -> str:
    project, relative = PurePosixPath(project_id), PurePosixPath(stored_name)
    if not project_id or not stored_name or project.is_absolute() or relative.is_absolute() or ".." in project.parts or ".." in relative.parts:
        raise ValueError("Invalid object storage key")
    return (project / relative).as_posix()

class ObjectStorage:
    def __init__(self) -> None:
        self._client = None
        if settings.object_storage_backend == "s3":
            required = (settings.object_storage_endpoint_url, settings.object_storage_bucket, settings.object_storage_access_key_id, settings.object_storage_secret_access_key)
            if not all(required):
                raise RuntimeError("S3-compatible object storage is missing required configuration")
            import boto3
            self._client = boto3.client("s3", endpoint_url=settings.object_storage_endpoint_url,
                aws_access_key_id=settings.object_storage_access_key_id,
                aws_secret_access_key=settings.object_storage_secret_access_key,
                region_name=settings.object_storage_region)
        elif settings.object_storage_backend != "local":
            raise RuntimeError("OBJECT_STORAGE_BACKEND must be 'local' or 's3'")

    @property
    def is_remote(self) -> bool:
        return self._client is not None

    def put_file(self, source: Path, project_id: str, stored_name: str) -> None:
        key = _safe_key(project_id, stored_name)
        if self._client:
            self._client.upload_file(str(source), settings.object_storage_bucket, key)
            return
        destination = (Path(settings.storage_dir).resolve() / project_id / stored_name).resolve()
        root = (Path(settings.storage_dir).resolve() / project_id).resolve()
        if root not in destination.parents:
            raise ValueError("Local storage path escaped project directory")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.resolve() != destination:
            shutil.copy2(source, destination)

    def download_to_path(self, project_id: str, stored_name: str, destination: Path) -> Path:
        key = _safe_key(project_id, stored_name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if self._client:
            self._client.download_file(settings.object_storage_bucket, key, str(destination))
        else:
            source = (Path(settings.storage_dir).resolve() / project_id / stored_name).resolve()
            root = (Path(settings.storage_dir).resolve() / project_id).resolve()
            if root not in source.parents or not source.is_file():
                raise FileNotFoundError("Stored audio asset is unavailable")
            if source != destination.resolve():
                shutil.copy2(source, destination)
        return destination

    def create_presigned_upload_url(self, project_id: str, stored_name: str, content_type: str, size_bytes: int) -> str:
        if not self._client:
            raise RuntimeError("Direct uploads require S3-compatible object storage")
        key = _safe_key(project_id, stored_name)
        return self._client.generate_presigned_url(
            "put_object",
            Params={"Bucket": settings.object_storage_bucket, "Key": key, "ContentType": content_type, "ContentLength": size_bytes},
            ExpiresIn=settings.object_storage_presign_expires_seconds,
        )

    def promote_object(self, project_id: str, source_name: str, destination_name: str) -> None:
        if not self._client:
            raise RuntimeError("Object promotion requires S3-compatible object storage")
        source_key = _safe_key(project_id, source_name)
        destination_key = _safe_key(project_id, destination_name)
        self._client.copy_object(
            Bucket=settings.object_storage_bucket,
            CopySource={"Bucket": settings.object_storage_bucket, "Key": source_key},
            Key=destination_key,
        )
        # The presigned URL can only write the temporary incoming key. The
        # finalized asset is copied to a different key that URL cannot modify.
        try:
            self._client.delete_object(Bucket=settings.object_storage_bucket, Key=source_key)
        except Exception:
            # A bucket lifecycle rule should expire leftover incoming objects.
            pass

    def object_size(self, project_id: str, stored_name: str) -> int:
        if not self._client:
            raise RuntimeError("Object metadata requires S3-compatible object storage")
        key = _safe_key(project_id, stored_name)
        return int(self._client.head_object(Bucket=settings.object_storage_bucket, Key=key)["ContentLength"])

    def iter_file(self, project_id: str, stored_name: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        key = _safe_key(project_id, stored_name)
        if self._client:
            body = self._client.get_object(Bucket=settings.object_storage_bucket, Key=key)["Body"]
            try:
                while chunk := body.read(chunk_size):
                    yield chunk
            finally:
                body.close()
            return
        source = (Path(settings.storage_dir).resolve() / project_id / stored_name).resolve()
        root = (Path(settings.storage_dir).resolve() / project_id).resolve()
        if root not in source.parents or not source.is_file():
            raise FileNotFoundError("Stored audio asset is unavailable")
        with source.open("rb") as stream:
            while chunk := stream.read(chunk_size):
                yield chunk

    def delete(self, project_id: str, stored_name: str) -> None:
        key = _safe_key(project_id, stored_name)
        if self._client:
            self._client.delete_object(Bucket=settings.object_storage_bucket, Key=key)
        else:
            path = (Path(settings.storage_dir).resolve() / project_id / stored_name).resolve()
            root = (Path(settings.storage_dir).resolve() / project_id).resolve()
            if root in path.parents:
                path.unlink(missing_ok=True)

    def delete_project(self, project_id: str) -> int:
        """Remove only objects stored under one validated project prefix."""
        if (
            not project_id
            or project_id in {".", ".."}
            or "/" in project_id
            or "\\" in project_id
        ):
            raise ValueError("Invalid project storage identifier")

        prefix = _safe_key(project_id, "_project_prefix_marker")[:-len("_project_prefix_marker")]
        if self._client:
            deleted = 0
            continuation_token = None
            while True:
                request = {"Bucket": settings.object_storage_bucket, "Prefix": prefix}
                if continuation_token:
                    request["ContinuationToken"] = continuation_token
                page = self._client.list_objects_v2(**request)
                keys = [
                    item["Key"] for item in page.get("Contents", [])
                    if item.get("Key", "").startswith(prefix)
                ]
                for offset in range(0, len(keys), 1000):
                    batch = keys[offset:offset + 1000]
                    response = self._client.delete_objects(
                        Bucket=settings.object_storage_bucket,
                        Delete={"Objects": [{"Key": key} for key in batch], "Quiet": True},
                    )
                    if response.get("Errors"):
                        raise RuntimeError("Object storage reported errors while deleting project files")
                    deleted += len(batch)
                if not page.get("IsTruncated"):
                    return deleted
                continuation_token = page.get("NextContinuationToken")
                if not continuation_token:
                    raise RuntimeError("Object storage returned a truncated page without a continuation token")

        storage_root = Path(settings.storage_dir).resolve()
        candidate = storage_root / project_id
        if candidate.is_symlink():
            raise ValueError("Refusing to delete a symlinked project directory")
        project_root = candidate.resolve()
        if storage_root not in project_root.parents:
            raise ValueError("Project storage path escaped the storage root")
        if project_root.exists():
            shutil.rmtree(project_root)
        return 0

storage = ObjectStorage()
