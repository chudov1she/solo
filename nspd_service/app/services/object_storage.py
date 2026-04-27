from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

import boto3

from app.core import runtime as runtime_settings
from app.core.config import settings


class ObjectStorageService:
    def __init__(self) -> None:
        self.enabled = bool(runtime_settings.object_storage_enabled())
        self.bucket = runtime_settings.object_storage_bucket()
        self.endpoint = runtime_settings.object_storage_endpoint_url()
        self.region = runtime_settings.object_storage_region()
        self.public_base_url = runtime_settings.object_storage_public_base_url()
        self._client = None

    def is_configured(self) -> bool:
        return bool(
            self.enabled
            and self.bucket
            and settings.object_storage_access_key
            and settings.object_storage_secret_key
            and self.endpoint
        )

    def _get_client(self):
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint,
                region_name=self.region,
                aws_access_key_id=settings.object_storage_access_key,
                aws_secret_access_key=settings.object_storage_secret_key,
            )
        return self._client

    def upload_file(self, local_path: Path, key: str, content_type: str | None = None) -> str:
        client = self._get_client()
        extra_args = {"ACL": "public-read"}
        if content_type:
            extra_args["ContentType"] = content_type
        client.upload_file(str(local_path), self.bucket, key, ExtraArgs=extra_args)
        return self.build_public_url(key)

    def download_bytes(self, key: str) -> tuple[bytes, str | None]:
        client = self._get_client()
        obj = client.get_object(Bucket=self.bucket, Key=key)
        body = obj["Body"].read()
        content_type = obj.get("ContentType")
        return body, content_type

    def delete_prefix(self, prefix: str) -> int:
        client = self._get_client()
        deleted = 0
        continuation_token: str | None = None
        while True:
            kwargs = {"Bucket": self.bucket, "Prefix": prefix}
            if continuation_token:
                kwargs["ContinuationToken"] = continuation_token
            response = client.list_objects_v2(**kwargs)
            contents = response.get("Contents", [])
            if contents:
                keys = [{"Key": item["Key"]} for item in contents if item.get("Key")]
                if keys:
                    client.delete_objects(Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True})
                    deleted += len(keys)
            if not response.get("IsTruncated"):
                break
            continuation_token = response.get("NextContinuationToken")
        return deleted

    def build_public_url(self, key: str) -> str:
        if self.public_base_url:
            base = self.public_base_url.rstrip("/")
            return f"{base}/{key}"
        endpoint = (self.endpoint or "").rstrip("/")
        bucket = (self.bucket or "").strip()
        return f"{endpoint}/{bucket}/{key}"

    def key_from_public_url(self, file_url: str) -> str | None:
        """Derive object key from a stored public or path-style HTTPS URL (legacy rows)."""
        parsed = urlparse(file_url)
        if parsed.scheme not in {"http", "https"}:
            return None
        path = unquote(parsed.path or "")
        bucket = (self.bucket or "").strip()
        if bucket and path.startswith(f"/{bucket}/"):
            return path[len(bucket) + 2 :].lstrip("/")
        if path.startswith("/"):
            return path[1:].lstrip("/")
        return None


def guess_content_type(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if suffix == ".png":
        return "image/png"
    if suffix == ".jpg" or suffix == ".jpeg":
        return "image/jpeg"
    if suffix == ".txt":
        return "text/plain; charset=utf-8"
    return None
