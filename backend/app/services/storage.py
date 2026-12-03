"""S3-compatible object storage (SeaweedFS locally, S3/R2 in production).

Public files (photos) go to the public bucket (anonymous read) and are served directly.
Private files (hotel documents) go to `<bucket>-private` and are shared only via short-lived
signed URLs.
"""

import asyncio
import contextlib
import io
import uuid
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import AppError

IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
DOC_TYPES = {**IMAGE_TYPES, "application/pdf": "pdf"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_DOC_BYTES = 10 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024


@lru_cache
def _client(endpoint: str) -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=s.s3_access_key,
        aws_secret_access_key=s.s3_secret_key,
        region_name=s.s3_region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def public_url(key: str) -> str:
    s = get_settings()
    base = s.s3_public_url.rstrip("/")
    return f"{base}/{s.s3_bucket}/{key}" if s.s3_public_bucket_prefix else f"{base}/{key}"


async def read_upload(file: UploadFile, *, private: bool = False) -> bytes:
    """Validate MIME type first, then stream up to the size limit before closing."""
    allowed, max_bytes = (DOC_TYPES, MAX_DOC_BYTES) if private else (IMAGE_TYPES, MAX_IMAGE_BYTES)
    content_type = file.content_type or ""
    if content_type not in allowed:
        raise AppError("UNSUPPORTED_FILE", "This file type isn't supported.", 415)
    buf = bytearray()
    while chunk := await file.read(UPLOAD_CHUNK_BYTES):
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise AppError(
                "FILE_TOO_LARGE", f"Files must be under {max_bytes // 1_048_576} MB.", 413
            )
    return bytes(buf)


def _check(content_type: str, data: bytes, allowed: dict[str, str], max_bytes: int) -> str:
    if content_type not in allowed:
        raise AppError("UNSUPPORTED_FILE", "This file type isn't supported.", 415)
    if len(data) > max_bytes:
        raise AppError("FILE_TOO_LARGE", f"Files must be under {max_bytes // 1_048_576} MB.", 413)
    ext = allowed[content_type]
    valid = {
        "jpg": data.startswith(b"\xff\xd8\xff"),
        "png": data.startswith(b"\x89PNG"),
        "webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        "pdf": data.startswith(b"%PDF"),
    }[ext]
    if not valid:
        raise AppError("UNSUPPORTED_FILE", "The file content doesn't match its type.", 415)
    return ext


def _sanitize_image(ext: str, data: bytes) -> bytes:
    """Decode and re-encode images to reject polyglots and strip EXIF/GPS metadata."""
    fmt_map = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP"}
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.load()
            clean = ImageOps.exif_transpose(raw) or raw
            if ext == "jpg" and clean.mode not in ("RGB", "L"):
                clean = clean.convert("RGB")
            out = io.BytesIO()
            save_kw: dict[str, Any] = {"optimize": True}
            if ext in ("jpg", "webp"):
                save_kw["quality"] = 88
            clean.save(out, format=fmt_map[ext], **save_kw)
            return out.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise AppError(
            "UNSUPPORTED_FILE", "The image file is invalid or unsupported.", 415
        ) from exc


async def upload(prefix: str, content_type: str, data: bytes, private: bool = False) -> str:
    """Upload bytes and return the object key."""
    allowed, limit = (DOC_TYPES, MAX_DOC_BYTES) if private else (IMAGE_TYPES, MAX_IMAGE_BYTES)
    ext = _check(content_type, data, allowed, limit)
    if ext in ("jpg", "png", "webp"):
        data = await asyncio.to_thread(_sanitize_image, ext, data)
    key = f"{prefix}/{uuid.uuid4().hex}.{ext}"
    s = get_settings()
    try:
        await asyncio.to_thread(
            _client(s.s3_endpoint).put_object,
            Bucket=bucket(private),
            Key=key,
            Body=data,
            ContentType=content_type,
        )
    except Exception as exc:
        raise AppError("STORAGE_ERROR", "Upload failed. Please try again.", 502) from exc
    return key


def bucket(private: bool = False) -> str:
    name = get_settings().s3_bucket
    return f"{name}-private" if private else name


async def remove(key: str, private: bool = False) -> None:
    s = get_settings()
    # removing a stale object must never fail the request
    with contextlib.suppress(Exception):
        await asyncio.to_thread(
            _client(s.s3_endpoint).delete_object, Bucket=bucket(private), Key=key
        )


def key_from_url(url: str) -> str | None:
    s = get_settings()
    base = s.s3_public_url.rstrip("/")
    prefix = f"{base}/{s.s3_bucket}/" if s.s3_public_bucket_prefix else f"{base}/"
    return url[len(prefix) :] if url.startswith(prefix) else None


def signed_url(key: str, minutes: int = 10) -> str:
    s = get_settings()
    endpoint = s.s3_presign_endpoint or s.s3_public_url
    url: str = _client(endpoint).generate_presigned_url(
        "get_object",
        Params={
            "Bucket": bucket(private=True),
            "Key": key,
            "ResponseContentDisposition": "attachment",
        },
        ExpiresIn=minutes * 60,
    )
    return url
