import os

import boto3


def _region() -> str:
    return str(
        os.environ.get("TIME4PADEL_AWS_REGION") or os.environ.get("AWS_REGION") or "us-east-1"
    )


def media_bucket() -> str | None:
    v = os.environ.get("T4P_MEDIA_BUCKET")
    return str(v) if v else None


def presign_venue_hero_get(key: str | None) -> str | None:
    """Return a time-limited GET URL for a venue hero image, or None if no bucket or key."""
    bucket = media_bucket()
    if not bucket or not key:
        return None
    s3 = boto3.client("s3", region_name=_region())
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=3600,
    )
