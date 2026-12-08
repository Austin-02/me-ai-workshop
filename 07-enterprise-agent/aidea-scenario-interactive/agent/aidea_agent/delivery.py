"""File delivery to Gemini Enterprise (PPTX, Markdown, and on-demand HTML).

Primary: A2A FilePart with inline bytes (FileWithBytes, base64) in the final message.
Fallback / dual mode: upload to a private GCS bucket and return a short-lived V4 signed URL behind an A2UI button using
the catalog function `openUrl`. Bucket name via AIDEA_GCS_BUCKET (no default; bucket must remain private with object
lifecycle cleanup). Signing on Cloud Run uses the IAM signBlob API.
Mode: AIDEA_FILE_DELIVERY = inline | signed_url | both  (default inline).
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import logging
import os
import re
import uuid

from a2a.types import FilePart, FileWithBytes, Part

from .ppt_client import PPTX_MIME

log = logging.getLogger(__name__)

MD_MIME = "text/markdown"
HTML_MIME = "text/html"
MAX_SIGNED_MINUTES = 120


class DeliveryError(RuntimeError):
    """Client-safe file delivery error (message is safe to display; never contains secrets or URLs)."""

    def __init__(self, user_message: str, code: str = "delivery_error"):
        super().__init__(user_message)
        self.user_message = user_message
        self.code = code


def mode() -> str:
    m = (os.getenv("AIDEA_FILE_DELIVERY") or "inline").strip().lower()
    return m if m in ("inline", "signed_url", "both") else "inline"


def signed_url_minutes() -> int:
    raw = os.getenv("AIDEA_SIGNED_URL_MINUTES", "30")
    try:
        val = int(raw)
    except ValueError:
        val = 30
    return max(1, min(MAX_SIGNED_MINUTES, val))


def safe_filename(name: str, fallback: str = "aidea_output.bin") -> str:
    base = os.path.basename(name or "").strip()
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return base or fallback


def file_part(data: bytes, name: str, mime_type: str = PPTX_MIME) -> Part:
    clean_name = safe_filename(name)
    return Part(
        root=FilePart(
            file=FileWithBytes(
                bytes=base64.b64encode(data).decode(),
                mime_type=mime_type,
                name=clean_name,
            )
        )
    )


def _signed_url_sync(data: bytes, name: str, minutes: int, mime_type: str = PPTX_MIME) -> str:
    bucket = (os.environ.get("AIDEA_GCS_BUCKET") or "").strip()
    if not bucket:
        raise DeliveryError(
            "文件下载链接暂不可用（未配置私有存储桶），请改用会话内文件附件或联系管理员检查存储配置。",
            code="missing_bucket",
        )
    clean_name = safe_filename(name)
    clamped = max(1, min(MAX_SIGNED_MINUTES, int(minutes)))
    try:
        import google.auth
        import google.auth.transport.requests
        from google.cloud import storage

        creds, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())
        client = storage.Client(credentials=creds, project=project)
        # Private object key with random UUID; never calls make_public or modifies ACLs.
        blob = client.bucket(bucket).blob(f"aidea/{dt.date.today():%Y%m%d}/{uuid.uuid4().hex}/{clean_name}")
        blob.upload_from_string(data, content_type=mime_type)
        sa_email = getattr(creds, "service_account_email", None) or os.environ.get("AIDEA_SIGNER_SA")
        url = blob.generate_signed_url(
            version="v4",
            expiration=dt.timedelta(minutes=clamped),
            method="GET",
            service_account_email=sa_email,
            access_token=creds.token,
            response_disposition=f'attachment; filename="{clean_name}"',
        )
        if not url or not url.startswith("https://"):
            raise DeliveryError("文件限时下载链接生成异常，请稍后重试。", code="invalid_signed_url")
        return url
    except DeliveryError:
        raise
    except Exception as exc:  # noqa: BLE001 — sanitize internal auth/storage errors
        log.warning("AIDEA_DELIVERY_ERR %s", type(exc).__name__)
        raise DeliveryError(
            "限时下载链接生成失败（签名或私有存储服务暂不可用），请稍后重试。",
            code=type(exc).__name__,
        ) from None


async def signed_url(data: bytes, name: str, minutes: int = 30, mime_type: str = PPTX_MIME) -> str:
    return await asyncio.to_thread(_signed_url_sync, data, name, minutes, mime_type)


def save_local(data: bytes, name: str) -> str | None:
    d = os.getenv("AIDEA_LOCAL_OUT_DIR")
    if not d:
        return None
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, safe_filename(name))
    with open(p, "wb") as f:
        f.write(data)
    return p
