import os
import logging
import uuid
from functools import lru_cache


BUCKET_NAME = "study-materials"
SIGNED_URL_TTL_SECONDS = 3600
logger = logging.getLogger(__name__)


def create_client(*args, **kwargs):
    from supabase import create_client as supabase_create_client

    return supabase_create_client(*args, **kwargs)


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


def _bucket_exists(client, bucket_name):
    for bucket in client.storage.list_buckets():
        name = bucket.get("name") if isinstance(bucket, dict) else getattr(bucket, "name", None)
        if name == bucket_name:
            return True
    return False


def _ensure_bucket(client, bucket_name):
    if not _bucket_exists(client, bucket_name):
        client.storage.create_bucket(bucket_name, options={"public": True})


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


def upload_file(file_bytes, file_name, content_type):
    extension = os.path.splitext(file_name)[1].lower()
    if extension not in {".pdf", ".docx"}:
        raise ValueError("Only PDF and DOCX documents can be stored.")
    object_path = f"notes/{uuid.uuid4().hex}{extension}"
    client = _client()
    _ensure_bucket(client, BUCKET_NAME)
    bucket = client.storage.from_(BUCKET_NAME)
    bucket.upload(
        object_path,
        file_bytes,
        {
            "content-type": content_type,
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


def upload_pdf(file_bytes):
    return upload_file(file_bytes, "upload.pdf", "application/pdf")


def upload_community_image(file_bytes, extension, content_type):
    allowed_types = {
        ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
        ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
        ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
        ".webp": ("image/webp", b"RIFF"),
    }
    image_type = allowed_types.get(extension.lower())
    if not image_type or content_type != image_type[0]:
        raise ValueError("Only PNG, JPG, and WEBP images can be stored.")
    if not file_bytes.startswith(image_type[1]):
        raise ValueError("The uploaded file is not a valid image.")
    if extension.lower() == ".webp" and file_bytes[8:12] != b"WEBP":
        raise ValueError("The uploaded file is not a valid WEBP image.")

    object_path = f"community/{uuid.uuid4().hex}{extension.lower()}"
    client = _client()
    _ensure_bucket(client, BUCKET_NAME)
    client.storage.from_(BUCKET_NAME).upload(
        object_path,
        file_bytes,
        {
            "content-type": content_type,
            "upsert": "false",
            "cache-control": "3600",
        },
    )
    return object_path


def create_community_image_url(object_path):
    bucket = _client().storage.from_(BUCKET_NAME)
    return _signed_url_response_url(
        bucket.create_signed_url(object_path, SIGNED_URL_TTL_SECONDS)
    )


def delete_community_image(object_path):
    _client().storage.from_(BUCKET_NAME).remove([object_path])


def create_pdf_url(object_path):
    bucket = _client().storage.from_(BUCKET_NAME)
    return _signed_url_response_url(
        bucket.create_signed_url(object_path, SIGNED_URL_TTL_SECONDS)
    )


def delete_pdf(object_path):
    _client().storage.from_(BUCKET_NAME).remove([object_path])


def log_note_activity(action, note, user):
    try:
        supabase = _client()
        module = getattr(note, "module_number", None)
        if module is None:
            module = getattr(note, "module", "")
        if not isinstance(module, (str, int, float, bool, type(None))):
            module = getattr(module, "module_number", None) or getattr(module, "title", "")
        statuses = {"UPLOADED": "VISIBLE", "DELETED": "DELETED"}
        activity = {
            "action": action,
            "status": statuses.get(action, "DELETED"),
            "note_id": getattr(note, "id", None),
            "note_title": getattr(note, "title", ""),
            "subject_code": getattr(note, "subject_code", ""),
            "branch": getattr(note, "branch", ""),
            "semester": getattr(note, "semester", ""),
            "module": module,
            "file_path": getattr(note, "file_path", None) or getattr(note, "storage_path", ""),
            "file_url": getattr(note, "file_url", ""),
            "user_id": getattr(user, "id", None),
            "user_name": (
                getattr(user, "name", None)
                or getattr(user, "username", None)
                or getattr(user, "full_name", "")
            ),
            "user_email": getattr(user, "email", ""),
        }
        response = supabase.table("note_activity_logs").insert(activity).execute()
        print("SUPABASE LOG SUCCESS:", repr(response))
    except Exception as e:
        logger.exception(
            "Could not log %s activity for note %s",
            action,
            getattr(note, "id", None),
        )
        print("SUPABASE LOG ERROR:", repr(e))
