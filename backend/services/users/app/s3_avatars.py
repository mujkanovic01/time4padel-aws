import os
import re
import uuid

import boto3
from fastapi import HTTPException, status

# Allowed S3 / browser Content-Type values for profile photos (presign upload).
_AVATAR_CONTENT_TYPE_RE = re.compile(
    r"^image/(?:jpeg|jpg|pjpeg|png|webp)$",
    re.IGNORECASE,
)


def _region() -> str:
    return (
        str(os.environ.get("TIME4PADEL_AWS_REGION") or os.environ.get("AWS_REGION") or "us-east-1")
    )


def media_bucket() -> str | None:
    v = os.environ.get("T4P_MEDIA_BUCKET")
    return str(v) if v else None


def assert_avatar_content_type(content_type: str) -> str:
    """Return normalized content type or raise 400 if not allowed for avatar uploads."""
    raw = (content_type or "image/jpeg").strip()
    if not _AVATAR_CONTENT_TYPE_RE.match(raw):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported content type. Use image/jpeg, image/png, or image/webp.",
        )
    if raw.lower() in ("image/jpg", "image/pjpeg"):
        return "image/jpeg"
    return raw


def presign_avatar_put(*, sub: str, content_type: str) -> tuple[str, str, str] | None:
    content_type = assert_avatar_content_type(content_type)
    bucket = media_bucket()
    if not bucket:
        return None
    ext = "jpg"
    if "png" in content_type.lower():
        ext = "png"
    elif "webp" in content_type.lower():
        ext = "webp"
    key = f"avatars/{sub}/{uuid.uuid4().hex}.{ext}"
    s3 = boto3.client("s3", region_name=_region())
    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=300,
    )
    return url, key, bucket


def presign_get_object(key: str) -> str | None:
    bucket = media_bucket()
    if not bucket or not key:
        return None
    s3 = boto3.client("s3", region_name=_region())
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=3600,
    )
