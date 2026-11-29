import os
import logging
import uuid
from functools import lru_cache

from supabase import create_client


BUCKET_NAME = "study-materials"
SIGNED_URL_TTL_SECONDS = 3600
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Supabase Storage is not configured. Set SUPABASE_URL and "
            "SUPABASE_KEY or SUPABASE_SERVICE_ROLE_KEY."
        )
    return create_client(supabase_url, supabase_key)


def _signed_url_response_url(response):
    if isinstance(response, dict):
        url = response.get("signedURL") or response.get("signedUrl") or response.get("signed_url")
    else:
        url = (
            getattr(response, "signedURL", None)
            or getattr(response, "signedUrl", None)
            or getattr(response, "signed_url", None)
        )
    if not url:
        raise RuntimeError("Supabase did not return a signed PDF URL.")
    return url


def upload_pdf(file_bytes):
    object_path = f"notes/{uuid.uuid4().hex}.pdf"
    bucket = _client().storage.from_(BUCKET_NAME)
    bucket.upload(
        object_path,
        file_bytes,
        {
            "content-type": "application/pdf",
            "upsert": "false",
            "cache-control": "3600",
        },
    )
    try:
        file_url = _signed_url_response_url(
            bucket.create_signed_url(object_path, SIGNED_URL_TTL_SECONDS)
        )
    except Exception:
        try:
            bucket.remove([object_path])
        except Exception:
            logger.exception("Could not clean up a Supabase object after URL creation failed")
        raise
    return object_path, file_url


def create_pdf_url(object_path):
    bucket = _client().storage.from_(BUCKET_NAME)
    return _signed_url_response_url(
        bucket.create_signed_url(object_path, SIGNED_URL_TTL_SECONDS)
    )


def delete_pdf(object_path):
    _client().storage.from_(BUCKET_NAME).remove([object_path])
