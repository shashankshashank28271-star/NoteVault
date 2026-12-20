# Supabase Storage operations for NoteVault documents and community images.
# Changes here can affect uploads, viewing, downloads, and file deletion.

import logging
import os
import uuid
from threading import Lock
from time import time

from werkzeug.utils import secure_filename


# CONTROLS: Stores the storage bucket name value for this module.
STORAGE_BUCKET_NAME = "study-materials"
# CONTROLS: Stores the public avatar bucket name for this module.
AVATAR_BUCKET_NAME = "avatars"
# CONTROLS: Stores the maximum profile avatar size.
MAX_AVATAR_FILE_SIZE_BYTES = 2 * 1024 * 1024
# CONTROLS: Stores the signed url ttl seconds value for this module.
SIGNED_URL_TTL_SECONDS = 3600
# CONTROLS: Stores the maximum accepted document size for this module.
MAX_UPLOAD_SIZE_BYTES = 25 * 1024 * 1024
MAX_UPLOAD_SIZE_ERROR_MESSAGE = (
    "File is larger than 25 MB. Please compress it and upload again."
)
# CONTROLS: Stores the pdf signature value for this module.
PDF_SIGNATURE = b"%PDF-"
# CONTROLS: Stores the logger value for this module.
logger = logging.getLogger(__name__)
# CONTROLS: Stores the client lock value for this module.
_client_lock = Lock()
# CONTROLS: Stores the admin client value for this module.
_admin_client = None
# CONTROLS: Stores the service-role client value for this module.
_service_role_client_instance = None
# CONTROLS: Stores the public client value for this module.
_public_client = None
# CONTROLS: Stores the notes storage client value for this module.
_notes_storage_client = None


# CONTROLS: Creates a Supabase API client with the supplied credentials.
def create_client(*args, **kwargs):
    from supabase import create_client as supabase_create_client

    return supabase_create_client(*args, **kwargs)


# CONTROLS: Returns a cached Supabase client or creates one using configured keys.
def _supabase_client(public=False):
    global _admin_client, _public_client
    with _client_lock:
        # CONTROLS: Stores the client value for the supabase client workflow.
        client = _public_client if public else _admin_client
        if client is not None:
            return client

        # CONTROLS: Stores the supabase url value for the supabase client workflow.
        supabase_url = os.getenv("SUPABASE_URL")
        if public:
            # CONTROLS: Stores the supabase key value for the supabase client workflow.
            supabase_key = os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")
        else:
            # CONTROLS: Stores the supabase key value for the supabase client workflow.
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
        # CONTROLS: Stores the client value for the supabase client workflow.
        client = create_client(supabase_url, supabase_key)
        if public:
            # CONTROLS: Stores the public client value for the supabase client workflow.
            _public_client = client
        else:
            # CONTROLS: Stores the admin client value for the supabase client workflow.
            _admin_client = client
        return client


# CONTROLS: Returns the admin Supabase client for protected storage operations.
def _client():
    return _supabase_client()


# CONTROLS: Returns a cached client that requires the Supabase service-role key.
def _service_role_client():
    global _service_role_client_instance
    with _client_lock:
        if _service_role_client_instance is None:
            supabase_url = os.getenv("SUPABASE_URL")
            service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            if not supabase_url or not service_role_key:
                raise RuntimeError(
                    "Supabase service-role access is required for user activity. "
                    "Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
                )
            _service_role_client_instance = create_client(
                supabase_url,
                service_role_key,
            )
        return _service_role_client_instance


# CONTROLS: Returns the client used for note-file storage operations.
def _notes_client():
    global _notes_storage_client
    with _client_lock:
        if _notes_storage_client is None:
            # CONTROLS: Stores the supabase url value for the notes client workflow.
            supabase_url = os.getenv("SUPABASE_URL")
            # CONTROLS: Stores the service role key value for the notes client workflow.
            service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            if not supabase_url or not service_role_key:
                raise RuntimeError(
                    "Supabase note storage is not configured. Set SUPABASE_URL and "
                    "SUPABASE_SERVICE_ROLE_KEY."
                )
            # CONTROLS: Stores the notes storage client value for the notes client workflow.
            _notes_storage_client = create_client(supabase_url, service_role_key)
        return _notes_storage_client


# CONTROLS: Reads the signed upload URL and token from the Supabase response.
def _signed_upload_response_data(response):
    # CONTROLS: Stores the data value for the signed upload response data workflow.
    data = response.get("data", response) if isinstance(response, dict) else getattr(
        response, "data", response
    )
    if not isinstance(data, dict):
        raise RuntimeError("Supabase did not return a valid signed upload response.")
    # CONTROLS: Stores the temporary Supabase upload URL for the signed upload response data workflow.
    signed_url = data.get("signedURL") or data.get("signedUrl") or data.get("signed_url")
    # CONTROLS: Stores the signed upload token for the signed upload response data workflow.
    token = data.get("token")
    if not isinstance(signed_url, str) or not signed_url:
        raise RuntimeError("Supabase did not return a signed upload URL.")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Supabase did not return a signed upload token.")
    # CONTROLS: Stores the temporary Supabase upload URL for the signed upload response data workflow.
    signed_url = _absolute_storage_url(signed_url)
    return signed_url, token


# CONTROLS: Creates a signed URL for direct browser uploads to study-materials.
def create_note_upload_url(file_name, file_size):
    # CONTROLS: Stores the safe name value for the create note upload url workflow.
    safe_name = secure_filename(str(file_name or "").strip())
    # CONTROLS: Stores the extension value for the create note upload url workflow.
    extension = os.path.splitext(safe_name)[1].lower()
    if extension not in {".pdf", ".docx"}:
        raise ValueError("Only PDF and DOCX documents can be uploaded.")
    if type(file_size) is not int or file_size < 1:
        raise ValueError("The uploaded document size is invalid.")
    if file_size > MAX_UPLOAD_SIZE_BYTES:
        raise ValueError(MAX_UPLOAD_SIZE_ERROR_MESSAGE)

    # CONTROLS: Stores the document location in Supabase Storage for the create note upload url workflow.
    storage_path = f"notes/{uuid.uuid4().hex}{extension}"
    # CONTROLS: Stores the response value for the create note upload url workflow.
    response = _notes_client().storage.from_(STORAGE_BUCKET_NAME).create_signed_upload_url(
        storage_path
    )
    # CONTROLS: Stores the values for the temporary Supabase upload URL, the signed upload token for the create note upload url workflow.
    signed_url, token = _signed_upload_response_data(response)
    return {
        "signed_url": signed_url,
        "token": token,
        "storage_path": storage_path,
    }


# CONTROLS: Normalizes a note object path without including its bucket name.
def normalize_storage_path(storage_path):
    # CONTROLS: Stores the relative object path for the normalize storage path workflow.
    path = str(storage_path or "").strip().lstrip("/")
    bucket_prefix = f"{STORAGE_BUCKET_NAME}/"
    while path.startswith(bucket_prefix):
        path = path[len(bucket_prefix):]
    return path


# CONTROLS: Verifies the exact note object path exists in Supabase Storage.
def verify_note_upload(storage_path):
    # CONTROLS: Stores the relative object path for the verify note upload workflow.
    path = normalize_storage_path(storage_path)
    if not path:
        raise ValueError("The uploaded document path is invalid.")
    _notes_client().storage.from_(STORAGE_BUCKET_NAME).info(path)
    return path


# CONTROLS: Downloads a stored PDF or DOCX document from Supabase Storage.
def download_pdf(object_path):
    # CONTROLS: Stores the file bytes value for the download pdf workflow.
    path = normalize_storage_path(object_path)
    file_bytes = _notes_client().storage.from_(STORAGE_BUCKET_NAME).download(path)
    if not isinstance(file_bytes, bytes):
        raise RuntimeError("Supabase did not return a valid note document.")
    return file_bytes


# CONTROLS: Checks whether the requested Supabase Storage bucket exists.
def _bucket_exists(client, bucket_name):
    for bucket in client.storage.list_buckets():
        # CONTROLS: Stores the name value for the bucket exists workflow.
        name = bucket.get("name") if isinstance(bucket, dict) else getattr(bucket, "name", None)
        if name == bucket_name:
            return True
    return False


# CONTROLS: Creates the required Supabase Storage bucket when needed.
def _ensure_bucket(client, bucket_name):
    if not _bucket_exists(client, bucket_name):
        client.storage.create_bucket(bucket_name, options={"public": True})


# CONTROLS: Uploads a validated profile avatar to the public avatars bucket.
def upload_avatar(user_id, file_name, file_bytes, content_type):
    try:
        profile_user_id = str(uuid.UUID(str(user_id)))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("A valid Supabase user profile is required.") from error

    safe_name = secure_filename(str(file_name or "").strip())
    extension = os.path.splitext(safe_name)[1].lower()
    allowed_types = {
        ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
        ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
        ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
        ".webp": ("image/webp", b"RIFF"),
    }
    image_type = allowed_types.get(extension)
    if not image_type or content_type != image_type[0]:
        raise ValueError("Choose a PNG, JPG, JPEG, or WEBP image.")
    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise ValueError("The selected avatar image is empty or invalid.")
    if len(file_bytes) > MAX_AVATAR_FILE_SIZE_BYTES:
        raise ValueError("Avatar images must be 2 MB or smaller.")
    if not file_bytes.startswith(image_type[1]):
        raise ValueError("The selected file is not a valid image.")
    if extension == ".webp" and file_bytes[8:12] != b"WEBP":
        raise ValueError("The selected file is not a valid WEBP image.")

    object_path = f"{profile_user_id}/avatar{extension}"
    client = _client()
    _ensure_bucket(client, AVATAR_BUCKET_NAME)
    bucket = client.storage.from_(AVATAR_BUCKET_NAME)
    bucket.upload(
        object_path,
        file_bytes,
        {
            "content-type": content_type,
            "upsert": "true",
            "cache-control": "3600",
        },
    )
    public_url = bucket.get_public_url(object_path)
    return f"{public_url}?v={int(time() * 1000)}"


# CONTROLS: Reads the temporary file URL from a Supabase response.
def _signed_url_response_url(response):
    if isinstance(response, dict):
        # CONTROLS: Stores the url value for the signed url response url workflow.
        url = response.get("signedURL") or response.get("signedUrl") or response.get("signed_url")
    else:
        # CONTROLS: Stores the url value for the signed url response url workflow.
        url = (
            getattr(response, "signedURL", None)
            or getattr(response, "signedUrl", None)
            or getattr(response, "signed_url", None)
        )
    if not isinstance(url, str) or not url:
        raise RuntimeError("Supabase did not return a signed PDF URL.")
    return _absolute_storage_url(url)


# CONTROLS: Converts a relative Supabase Storage URL to a complete URL.
def _absolute_storage_url(url):
    if url.startswith("https://") or url.startswith("http://"):
        return url
    # CONTROLS: Stores the supabase url value for the absolute storage url workflow.
    supabase_url = os.getenv("SUPABASE_URL")
    if not supabase_url:
        raise RuntimeError("SUPABASE_URL is not configured.")
    if url.startswith("/storage/v1/"):
        return f"{supabase_url.rstrip('/')}{url}"
    if url.startswith("/"):
        return f"{supabase_url.rstrip('/')}/storage/v1{url}"
    return f"{supabase_url.rstrip('/')}/storage/v1/{url}"


# CONTROLS: Checks that the document content matches its PDF or DOCX extension.
def validate_document_signature(file_name, file_bytes):
    # CONTROLS: Stores the safe name value for the validate document signature workflow.
    safe_name = secure_filename(str(file_name or "").strip())
    # CONTROLS: Stores the extension value for the validate document signature workflow.
    extension = os.path.splitext(safe_name)[1].lower()
    # CONTROLS: Stores the signatures value for the validate document signature workflow.
    signatures = {
        ".pdf": (PDF_SIGNATURE,),
        ".docx": (b"PK\x03\x04",),
    }
    # CONTROLS: Stores the allowed signatures value for the validate document signature workflow.
    allowed_signatures = signatures.get(extension)
    if not safe_name or not allowed_signatures:
        raise ValueError("Only PDF and DOCX documents can be stored.")
    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise ValueError("The uploaded document is empty or invalid.")
    if len(file_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise ValueError(MAX_UPLOAD_SIZE_ERROR_MESSAGE)
    if not file_bytes.startswith(allowed_signatures):
        # CONTROLS: Stores the kind value for the validate document signature workflow.
        kind = "PDF" if extension == ".pdf" else "Word document"
        raise ValueError(f"Invalid file signature. The upload is not a valid {kind}.")
    return safe_name, extension


# CONTROLS: Uploads a community image to Supabase Storage.
def upload_community_image(file_bytes, extension, content_type):
    # CONTROLS: Stores the allowed types value for the upload community image workflow.
    allowed_types = {
        ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
        ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
        ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
        ".webp": ("image/webp", b"RIFF"),
    }
    # CONTROLS: Stores the image type value for the upload community image workflow.
    image_type = allowed_types.get(extension.lower())
    if not image_type or content_type != image_type[0]:
        raise ValueError("Only PNG, JPG, and WEBP images can be stored.")
    if not file_bytes.startswith(image_type[1]):
        raise ValueError("The uploaded file is not a valid image.")
    if extension.lower() == ".webp" and file_bytes[8:12] != b"WEBP":
        raise ValueError("The uploaded file is not a valid WEBP image.")

    # CONTROLS: Stores the object path value for the upload community image workflow.
    object_path = f"community/{uuid.uuid4().hex}{extension.lower()}"
    # CONTROLS: Stores the client value for the upload community image workflow.
    client = _client()
    _ensure_bucket(client, STORAGE_BUCKET_NAME)
    client.storage.from_(STORAGE_BUCKET_NAME).upload(
        object_path,
        file_bytes,
        {
            "content-type": content_type,
            "upsert": "false",
            "cache-control": "3600",
        },
    )
    return object_path


# CONTROLS: Creates a temporary viewing URL for a community image.
def create_community_image_url(object_path):
    # CONTROLS: Stores the bucket value for the create community image url workflow.
    bucket = _client().storage.from_(STORAGE_BUCKET_NAME)
    return _signed_url_response_url(
        bucket.create_signed_url(object_path, SIGNED_URL_TTL_SECONDS)
    )


# CONTROLS: Deletes a community image from Supabase Storage.
def delete_community_image(object_path):
    _client().storage.from_(STORAGE_BUCKET_NAME).remove([object_path])


# CONTROLS: Creates a temporary viewing URL for a stored note document.
def create_pdf_url(object_path):
    # CONTROLS: Stores the bucket value for the create pdf url workflow.
    bucket = _notes_client().storage.from_(STORAGE_BUCKET_NAME)
    return _signed_url_response_url(
        bucket.create_signed_url(
            normalize_storage_path(object_path), SIGNED_URL_TTL_SECONDS
        )
    )


# CONTROLS: Deletes a note document from Supabase Storage.
def delete_pdf(object_path):
    _notes_client().storage.from_(STORAGE_BUCKET_NAME).remove(
        [normalize_storage_path(object_path)]
    )


# CONTROLS: Records an upload or download action for a study note.
def log_note_activity(action, note, user):
    try:
        # CONTROLS: Stores the supabase value for the log note activity workflow.
        supabase = _client()
        # CONTROLS: Stores the module value for the log note activity workflow.
        module = getattr(note, "module_number", None)
        if module is None:
            # CONTROLS: Stores the module value for the log note activity workflow.
            module = getattr(note, "module", "")
        if not isinstance(module, (str, int, float, bool, type(None))):
            # CONTROLS: Stores the module value for the log note activity workflow.
            module = getattr(module, "module_number", None) or getattr(module, "title", "")
        # CONTROLS: Stores the statuses value for the log note activity workflow.
        statuses = {"UPLOADED": "VISIBLE", "DELETED": "DELETED"}
        # CONTROLS: Stores the activity value for the log note activity workflow.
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
        # CONTROLS: Stores the response value for the log note activity workflow.
        response = supabase.table("note_activity_logs").insert(activity).execute()
        print("SUPABASE LOG SUCCESS:", repr(response))
    except Exception as e:
        logger.exception(
            "Could not log %s activity for note %s",
            action,
            getattr(note, "id", None),
        )
        print("SUPABASE LOG ERROR:", repr(e))
