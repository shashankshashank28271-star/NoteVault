import json
import logging
import os
import uuid
from threading import Lock
from time import monotonic

import requests
from werkzeug.utils import secure_filename


BUCKET_NAME = "study-materials"
SIGNED_URL_TTL_SECONDS = 3600
MAX_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024
PDF_SIGNATURE = b"%PDF-"
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_DRIVE_API_URL = "https://www.googleapis.com/drive/v3"
logger = logging.getLogger(__name__)
_client_lock = Lock()
_drive_token_lock = Lock()
_admin_client = None
_public_client = None
_drive_access_token = None
_drive_access_token_expires_at = 0


def create_client(*args, **kwargs):
    from supabase import create_client as supabase_create_client

    return supabase_create_client(*args, **kwargs)


def _supabase_client(public=False):
    global _admin_client, _public_client
    with _client_lock:
        client = _public_client if public else _admin_client
        if client is not None:
            return client

        supabase_url = os.getenv("SUPABASE_URL")
        if public:
            supabase_key = os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")
        else:
            supabase_key = (
                os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY")
            )
        if not supabase_url or not supabase_key:
            if public:
                raise RuntimeError(
                    "Supabase public access is not configured. Set SUPABASE_URL and "
                    "SUPABASE_ANON_KEY or SUPABASE_KEY."
                )
            raise RuntimeError(
                "Supabase Storage is not configured. Set SUPABASE_URL and "
                "SUPABASE_KEY or SUPABASE_SERVICE_ROLE_KEY."
            )
        client = create_client(supabase_url, supabase_key)
        if public:
            _public_client = client
        else:
            _admin_client = client
        return client


def _client():
    return _supabase_client()


def _google_drive_credentials():
    client_id = os.getenv("GOOGLE_CLIENT_ID") or os.getenv("GOOGLE_DRIVE_CLIENT_ID")
    client_secret = (
        os.getenv("GOOGLE_CLIENT_SECRET") or os.getenv("GOOGLE_DRIVE_CLIENT_SECRET")
    )
    refresh_token = os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN")
    folder_id = os.getenv("GOOGLE_DRIVE_NOTES_FOLDER_ID")
    if not all((client_id, client_secret, refresh_token, folder_id)):
        raise RuntimeError(
            "Google Drive uploads are not configured. Set the Google Drive OAuth "
            "credentials, refresh token, and notes folder ID."
        )
    return client_id, client_secret, refresh_token, folder_id


def get_google_drive_access_token():
    global _drive_access_token, _drive_access_token_expires_at
    with _drive_token_lock:
        if _drive_access_token and monotonic() < _drive_access_token_expires_at:
            return _drive_access_token
        client_id, client_secret, refresh_token, _ = _google_drive_credentials()
        try:
            response = requests.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=15,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise RuntimeError("Could not obtain a Google Drive access token.") from error
        if not isinstance(payload, dict):
            raise RuntimeError("Google did not return a valid Drive access token.")
        access_token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if (
            not isinstance(access_token, str)
            or not access_token
            or not isinstance(expires_in, (int, float))
            or expires_in <= 0
        ):
            raise RuntimeError("Google did not return a valid Drive access token.")
        _drive_access_token = access_token
        _drive_access_token_expires_at = monotonic() + max(0, expires_in - 60)
        return access_token


def google_drive_upload_configuration():
    access_token = get_google_drive_access_token()
    _, _, _, folder_id = _google_drive_credentials()
    return access_token, folder_id


def verify_google_drive_file(file_id, expected_size):
    _, _, _, folder_id = _google_drive_credentials()
    try:
        response = requests.get(
            f"{GOOGLE_DRIVE_API_URL}/files/{file_id}",
            params={"fields": "id,name,mimeType,size,parents,webViewLink"},
            headers={"Authorization": f"Bearer {get_google_drive_access_token()}"},
            timeout=15,
        )
        response.raise_for_status()
        metadata = response.json()
    except (requests.RequestException, ValueError) as error:
        raise RuntimeError("Could not verify the uploaded Google Drive file.") from error

    if not isinstance(metadata, dict):
        raise RuntimeError("Google returned invalid Drive file metadata.")

    try:
        file_size = int(metadata.get("size", -1))
    except (TypeError, ValueError):
        file_size = -1
    if (
        metadata.get("id") != file_id
        or folder_id not in (metadata.get("parents") or [])
        or file_size != expected_size
        or file_size < 1
        or file_size > MAX_UPLOAD_SIZE_BYTES
    ):
        raise ValueError("The uploaded Google Drive file failed verification.")

    name = secure_filename(str(metadata.get("name") or "").strip())
    extension = os.path.splitext(name)[1].lower()
    allowed_types = {
        ".pdf": "application/pdf",
        ".docx": (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        ".doc": "application/msword",
    }
    content_type = allowed_types.get(extension)
    if not name or not content_type or metadata.get("mimeType") != content_type:
        raise ValueError("Only PDF, DOCX, and DOC documents can be stored.")
    return {
        "original_filename": name,
        "content_type": content_type,
        "file_size": file_size,
        "drive_file_id": file_id,
        "file_path": f"drive:{file_id}",
    }


def make_google_drive_file_public(file_id):
    headers = {"Authorization": f"Bearer {get_google_drive_access_token()}"}
    try:
        response = requests.get(
            f"{GOOGLE_DRIVE_API_URL}/files/{file_id}/permissions",
            params={"fields": "permissions(type,role)"},
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Google returned invalid Drive permissions.")
        permissions = payload.get("permissions", [])
        if not isinstance(permissions, list):
            raise RuntimeError("Google returned invalid Drive permissions.")
        if not any(
            permission.get("type") == "anyone"
            and permission.get("role") == "reader"
            for permission in permissions
        ):
            response = requests.post(
                f"{GOOGLE_DRIVE_API_URL}/files/{file_id}/permissions",
                json={"role": "reader", "type": "anyone"},
                headers=headers,
                timeout=15,
            )
            response.raise_for_status()
    except (requests.RequestException, ValueError) as error:
        raise RuntimeError(
            "Could not make the Google Drive document publicly readable."
        ) from error

    return {
        "view_url": f"https://drive.google.com/file/d/{file_id}/preview",
        "download_url": f"https://drive.google.com/uc?export=download&id={file_id}",
    }


def download_google_drive_file(file_id):
    try:
        response = requests.get(
            f"{GOOGLE_DRIVE_API_URL}/files/{file_id}",
            params={"alt": "media"},
            headers={"Authorization": f"Bearer {get_google_drive_access_token()}"},
            timeout=(10, 60),
            stream=True,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise RuntimeError("Could not download the Google Drive document.") from error
    return response


def delete_google_drive_file(file_id):
    try:
        response = requests.delete(
            f"{GOOGLE_DRIVE_API_URL}/files/{file_id}",
            headers={"Authorization": f"Bearer {get_google_drive_access_token()}"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise RuntimeError("Could not remove the Google Drive document.") from error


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


def validate_document_signature(file_name, file_bytes):
    safe_name = secure_filename(str(file_name or "").strip())
    extension = os.path.splitext(safe_name)[1].lower()
    signatures = {
        ".pdf": (PDF_SIGNATURE,),
        ".docx": (b"PK\x03\x04", OLE_SIGNATURE),
        ".doc": (OLE_SIGNATURE,),
    }
    allowed_signatures = signatures.get(extension)
    if not safe_name or not allowed_signatures:
        raise ValueError("Only PDF, DOCX, and DOC documents can be stored.")
    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise ValueError("The uploaded document is empty or invalid.")
    if len(file_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise ValueError("The uploaded document exceeds the 50 MB size limit.")
    if not file_bytes.startswith(allowed_signatures):
        kind = "PDF" if extension == ".pdf" else "Word document"
        raise ValueError(f"Invalid file signature. The upload is not a valid {kind}.")
    return safe_name, extension


def upload_file(file_bytes, file_name, content_type):
    _, extension = validate_document_signature(file_name, file_bytes)
    content_types = {
        ".pdf": "application/pdf",
        ".docx": (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        ".doc": "application/msword",
    }
    if content_type != content_types[extension]:
        raise ValueError("The document content type does not match its filename.")
    _, _, _, folder_id = _google_drive_credentials()
    safe_name = secure_filename(str(file_name).strip())
    boundary = f"notevault_{uuid.uuid4().hex}"
    metadata = json.dumps({"name": safe_name, "parents": [folder_id]}).encode("utf-8")
    body = b"".join(
        (
            f"--{boundary}\r\n".encode("ascii"),
            b"Content-Type: application/json; charset=UTF-8\r\n\r\n",
            metadata,
            b"\r\n",
            f"--{boundary}\r\n".encode("ascii"),
            f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode("ascii"),
        )
    )
    file_id = None
    try:
        response = requests.post(
            f"https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id"},
            headers={
                "Authorization": f"Bearer {get_google_drive_access_token()}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            data=body,
            timeout=(10, 120),
        )
        response.raise_for_status()
        file_id = response.json().get("id")
        if not isinstance(file_id, str) or not file_id:
            raise RuntimeError("Google Drive did not return an uploaded file ID.")
        stored_metadata = verify_google_drive_file(file_id, len(file_bytes))
        urls = make_google_drive_file_public(file_id)
    except (requests.RequestException, ValueError, RuntimeError) as error:
        if file_id:
            try:
                delete_google_drive_file(file_id)
            except Exception:
                logger.exception("Could not clean up a Google Drive upload after failure")
        if isinstance(error, RuntimeError):
            raise
        raise RuntimeError("Could not upload the document to Google Drive.") from error
    except Exception:
        if file_id:
            try:
                delete_google_drive_file(file_id)
            except Exception:
                logger.exception("Could not clean up a Google Drive upload after failure")
        raise

    return {
        **stored_metadata,
        **urls,
        "file_url": urls["view_url"],
    }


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
