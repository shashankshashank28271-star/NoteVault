import logging

from services.storage_service import _client


logger = logging.getLogger(__name__)
TABLE_NAME = "note_ai_cache"
PAGE_SIZE = 1000


def _data(response):
    rows = getattr(response, "data", None)
    return rows if isinstance(rows, list) else []


def find_cached_content(file_hash):
    client = _client()
    summary = None
    flashcards = None
    offset = 0
    while True:
        rows = _data(
            client.table(TABLE_NAME)
            .select("summary_text,flashcards_json")
            .eq("file_hash", file_hash)
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        for row in rows:
            summary = summary or row.get("summary_text")
            flashcards = flashcards or row.get("flashcards_json")
        if (summary and flashcards) or len(rows) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return {"summary_text": summary, "flashcards_json": flashcards}


def insert_note_record(note, user, extracted_text, cached_content):
    record = {
        "note_id": note.id,
        "title": note.title,
        "file_hash": note.file_hash,
        "storage_path": note.file_path,
        "file_name": note.original_filename,
        "content_type": note.content_type,
        "extracted_text": extracted_text,
        "summary_text": cached_content.get("summary_text"),
        "flashcards_json": cached_content.get("flashcards_json"),
        "uploader_name": user.full_name,
        "uploader_email": user.email,
        "is_active": True,
    }
    _client().table(TABLE_NAME).insert(record).execute()


def remove_note_record(note_id):
    _client().table(TABLE_NAME).delete().eq("note_id", note_id).execute()


def set_note_active(note_id, is_active):
    _client().table(TABLE_NAME).update({"is_active": is_active}).eq(
        "note_id", note_id
    ).execute()


def get_note_record(note_id):
    rows = _data(
        _client()
        .table(TABLE_NAME)
        .select(
            "note_id,file_hash,extracted_text,summary_text,flashcards_json,is_active"
        )
        .eq("note_id", note_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if not rows:
        return None

    record = rows[0]
    if not record.get("summary_text") or not record.get("flashcards_json"):
        cached = find_cached_content(record["file_hash"])
        record["summary_text"] = record.get("summary_text") or cached["summary_text"]
        record["flashcards_json"] = (
            record.get("flashcards_json") or cached["flashcards_json"]
        )
    return record


def update_cached_content(file_hash, field, content):
    if field not in {"summary_text", "flashcards_json"}:
        raise ValueError("Unsupported note cache field.")
    _client().table(TABLE_NAME).update({field: content}).eq(
        "file_hash", file_hash
    ).execute()


def top_contributors(limit=10):
    contributors = {}
    offset = 0
    client = _client()
    while True:
        rows = _data(
            client.table(TABLE_NAME)
            .select("uploader_name,uploader_email")
            .eq("is_active", True)
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        for row in rows:
            name = str(row.get("uploader_name") or "").strip()
            email = str(row.get("uploader_email") or "").strip()
            if not name or not email:
                logger.warning("Skipped an active note without uploader identity.")
                continue
            key = email.casefold()
            contributor = contributors.setdefault(key, {
                "name": name,
                "email": email,
                "upload_count": 0,
            })
            contributor["upload_count"] += 1
        if len(rows) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    ranked = sorted(
        contributors.values(),
        key=lambda contributor: (
            -contributor["upload_count"],
            contributor["name"].casefold(),
            contributor["email"].casefold(),
        ),
    )
    return ranked[:limit]
