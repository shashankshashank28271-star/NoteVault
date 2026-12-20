# Supabase note metadata queries and contributor rankings.
# Changes here can affect note discovery, uploader filters, and the dashboard leaderboard.

import logging
from copy import deepcopy
from threading import RLock
from time import monotonic

from services.storage_service import _client


# CONTROLS: Stores the logger value for this module.
logger = logging.getLogger(__name__)
# CONTROLS: Stores the table name value for this module.
TABLE_NAME = "note_ai_cache"
# CONTROLS: Stores the page size value for this module.
PAGE_SIZE = 1000
_PUBLIC_READ_CACHE_LOCK = RLock()
_PUBLIC_READ_CACHE = {}


def _cached_public_read(key, ttl_seconds, load_value):
    with _PUBLIC_READ_CACHE_LOCK:
        now = monotonic()
        cached = _PUBLIC_READ_CACHE.get(key)
        if cached and cached[0] > now:
            return deepcopy(cached[1])

        value = load_value()
        _PUBLIC_READ_CACHE[key] = (monotonic() + ttl_seconds, deepcopy(value))
        if len(_PUBLIC_READ_CACHE) > 256:
            for cache_key, entry in list(_PUBLIC_READ_CACHE.items()):
                if entry[0] <= now:
                    _PUBLIC_READ_CACHE.pop(cache_key, None)
            while len(_PUBLIC_READ_CACHE) > 256:
                _PUBLIC_READ_CACHE.pop(next(iter(_PUBLIC_READ_CACHE)))
        return deepcopy(value)


def _invalidate_public_read_cache():
    with _PUBLIC_READ_CACHE_LOCK:
        _PUBLIC_READ_CACHE.clear()


# CONTROLS: Handles data for the current NoteVault workflow.
def _data(response):
    # CONTROLS: Stores the rows value for the data workflow.
    rows = getattr(response, "data", None)
    return rows if isinstance(rows, list) else []


# CONTROLS: Finds previously extracted text for a document.
def find_cached_content(file_hash):
    # CONTROLS: Stores the summary value for the find cached content workflow.
    summary = None
    # CONTROLS: Stores the flashcards value for the find cached content workflow.
    flashcards = None
    # CONTROLS: Stores the offset value for the find cached content workflow.
    offset = 0
    try:
        client = _client()
        while True:
            # CONTROLS: Stores the rows value for the find cached content workflow.
            rows = _data(
                client.table(TABLE_NAME)
                .select("summary_text,flashcards_json")
                .eq("file_hash", file_hash)
                .range(offset, offset + PAGE_SIZE - 1)
                .execute()
            )
            for row in rows:
                # CONTROLS: Stores the summary value for the find cached content workflow.
                summary = summary or row.get("summary_text")
                # CONTROLS: Stores the flashcards value for the find cached content workflow.
                flashcards = flashcards or row.get("flashcards_json")
            if (summary and flashcards) or len(rows) < PAGE_SIZE:
                break
            # CONTROLS: Updates the offset value for the find cached content workflow.
            offset += PAGE_SIZE
    except Exception as exc:
        logger.warning(
            "Optional note AI cache read failed (%s).",
            type(exc).__name__,
        )
    return {"summary_text": summary, "flashcards_json": flashcards}


# CONTROLS: Saves the uploaded note metadata to Supabase.
def insert_note_record(note, user, extracted_text, cached_content):
    # CONTROLS: Stores the record value for the insert note record workflow.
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
    _client().table(TABLE_NAME).upsert(
        record,
        on_conflict="note_id",
    ).execute()
    _invalidate_public_read_cache()


# CONTROLS: Removes a note metadata record from Supabase.
def remove_note_record(note_id):
    _client().table(TABLE_NAME).delete().eq("note_id", note_id).execute()
    _invalidate_public_read_cache()


# CONTROLS: Changes whether a note appears in the active catalog.
def set_note_active(note_id, is_active):
    _client().table(TABLE_NAME).update({"is_active": is_active}).eq(
        "note_id", note_id
    ).execute()
    _invalidate_public_read_cache()


# CONTROLS: Finds active note records uploaded by one student.
def get_notes_for_uploader(email):
    # CONTROLS: Stores the account email address for the get notes for uploader workflow.
    email = str(email or "").strip().casefold()
    if not email:
        return {"name": "", "note_ids": []}

    contributor = _active_contributor_index().get(email)
    if not contributor:
        return {"name": email, "note_ids": []}
    return {
        "name": contributor["name"],
        "note_ids": contributor["note_ids"],
    }


def get_active_note_records():
    """Return the shared active-upload catalog stored in Supabase."""
    return _cached_public_read(
        ("active-note-records",),
        45,
        _load_active_note_records,
    )


def _note_upload_activity_index():
    return _cached_public_read(
        ("note-upload-activity-index",),
        45,
        _load_note_upload_activity_index,
    )


def _load_note_upload_activity_index():
    activity_by_note_id = {}
    offset = 0
    try:
        client = _client()
        while True:
            rows = _data(
                client.table("note_activity_logs")
                .select(
                    "note_id,note_title,subject_code,branch,semester,module,"
                    "file_path,file_url,user_id,user_name,user_email,action,status"
                )
                .eq("action", "UPLOADED")
                .range(offset, offset + PAGE_SIZE - 1)
                .execute()
            )
            for row in rows:
                try:
                    note_id = int(row.get("note_id"))
                except (TypeError, ValueError):
                    continue
                if note_id > 0:
                    activity_by_note_id[note_id] = row
            if len(rows) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
    except Exception:
        logger.warning(
            "Could not load note upload activity metadata; using the note AI catalog fields.",
            exc_info=True,
        )
    return activity_by_note_id


def _load_active_note_records():
    records = []
    offset = 0
    client = _client()
    activity_by_note_id = _note_upload_activity_index()
    while True:
        rows = _data(
            client.table(TABLE_NAME)
            .select(
                "note_id,title,storage_path,file_name,content_type,file_hash,"
                "uploader_name,uploader_email,is_active"
            )
            .eq("is_active", True)
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        for row in rows:
            try:
                note_id = int(row.get("note_id"))
            except (TypeError, ValueError):
                logger.warning("Skipped an active upload record without a valid note ID.")
                continue
            storage_path = str(row.get("storage_path") or "").strip()
            if note_id < 1 or not storage_path.startswith("notes/"):
                logger.warning("Skipped an active upload record without a valid storage path.")
                continue
            records.append({
                **row,
                "note_id": note_id,
                "activity": activity_by_note_id.get(note_id, {}),
            })
        if len(rows) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    return sorted(records, key=lambda record: record["note_id"], reverse=True)


def count_active_notes():
    """Count distinct valid notes in the active Supabase catalog."""
    return _cached_public_read(
        ("active-note-count",),
        45,
        _load_active_note_count,
    )


def _load_active_note_count():
    # Count the same active note catalog used by the contributor leaderboard,
    # without requiring uploader metadata for each available note.
    note_ids = set()
    offset = 0
    client = _client()
    while True:
        rows = _data(
            client.table(TABLE_NAME)
            .select("note_id")
            .eq("is_active", True)
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        for row in rows:
            try:
                note_id = int(row.get("note_id"))
            except (TypeError, ValueError):
                logger.warning("Skipped an active upload record without a valid note ID.")
                continue
            if note_id > 0:
                note_ids.add(note_id)
            else:
                logger.warning("Skipped an active upload record without a valid note ID.")
        if len(rows) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return len(note_ids)


def _active_contributor_index():
    return _cached_public_read(
        ("active-contributor-index",),
        45,
        _load_active_contributor_index,
    )


def _load_active_contributor_index():
    # CONTROLS: Stores the normalized contributors for the top contributors workflow.
    contributors = {}
    # CONTROLS: Stores the offset value for the get notes for uploader workflow.
    offset = 0
    # CONTROLS: Stores the client value for the top contributors workflow.
    client = _client()
    while True:
        # CONTROLS: Stores the rows value for the get notes for uploader workflow.
        rows = _data(
            client.table(TABLE_NAME)
            .select("note_id,uploader_name,uploader_email")
            .eq("is_active", True)
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        for row in rows:
            try:
                # CONTROLS: Stores the note id value for the top contributors workflow.
                note_id = int(row.get("note_id"))
            except (TypeError, ValueError):
                logger.warning("Skipped an active upload record without a valid note ID.")
                continue
            if note_id < 1:
                logger.warning("Skipped an active upload record without a valid note ID.")
                continue
            # CONTROLS: Stores the uploader email value for the top contributors workflow.
            email = str(row.get("uploader_email") or "").strip()
            row_name = str(row.get("uploader_name") or "").strip()
            if not email or not row_name:
                logger.warning("Skipped an active note without uploader identity.")
                continue
            # CONTROLS: Stores the key value for the top contributors workflow.
            key = email.casefold()
            # CONTROLS: Stores the contributor value for the top contributors workflow.
            contributor = contributors.setdefault(key, {
                "name": row_name,
                "email": email,
                "note_ids": [],
            })
            contributor["note_ids"].append(note_id)
        if len(rows) < PAGE_SIZE:
            break
        # CONTROLS: Updates the offset value for the get notes for uploader workflow.
        offset += PAGE_SIZE

    return contributors


# CONTROLS: Loads one note metadata record from Supabase.
def get_note_record(note_id):
    # CONTROLS: Stores the rows value for the get note record workflow.
    rows = _data(
        _client()
        .table(TABLE_NAME)
        .select(
            "note_id,title,file_hash,storage_path,file_name,content_type,"
            "uploader_name,uploader_email,extracted_text,summary_text,"
            "flashcards_json,is_active"
        )
        .eq("note_id", note_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    if not rows:
        return None

    # CONTROLS: Stores the record value for the get note record workflow.
    record = rows[0]
    try:
        note_id = int(record.get("note_id"))
    except (TypeError, ValueError):
        note_id = 0
    if note_id > 0:
        record["activity"] = _note_upload_activity_index().get(note_id, {})
    if not record.get("summary_text") or not record.get("flashcards_json"):
        # CONTROLS: Stores the cached value for the get note record workflow.
        file_hash = record.get("file_hash")
        cached = find_cached_content(file_hash) if file_hash else {}
        # CONTROLS: Stores the summary text value for the get note record workflow.
        record["summary_text"] = (
            record.get("summary_text") or cached.get("summary_text")
        )
        # CONTROLS: Stores the flashcards json value for the get note record workflow.
        record["flashcards_json"] = (
            record.get("flashcards_json") or cached.get("flashcards_json")
        )
    return record


# CONTROLS: Updates extracted text saved for a document.
def update_cached_content(file_hash, field, content):
    if field not in {"summary_text", "flashcards_json"}:
        raise ValueError("Unsupported note cache field.")
    try:
        _client().table(TABLE_NAME).update({field: content}).eq(
            "file_hash", file_hash
        ).execute()
    except Exception as exc:
        logger.warning(
            "Optional note AI cache write failed (%s).",
            type(exc).__name__,
        )



# CONTROLS: Returns the active note contributors ranked by uploaded-note count.
def top_contributors(limit=50):
    return _cached_public_read(
        ("top-contributors", int(limit)),
        45,
        lambda: _load_top_contributors(limit),
    )


def _load_top_contributors(limit):
    # CONTROLS: Stores the client value for the top contributors workflow.
    client = _client()
    # Both leaderboard counts and uploader lookups use this normalized active-row index.
    contributor_index = _active_contributor_index()
    # CONTROLS: Stores the ranked value for the top contributors workflow.
    ranked = sorted(
        (
            {
                "name": contributor["name"],
                "email": contributor["email"],
                "upload_count": len(contributor["note_ids"]),
            }
            for contributor in contributor_index.values()
        ),
        key=lambda contributor: (
            -contributor["upload_count"],
            contributor["name"].casefold(),
            contributor["email"].casefold(),
        ),
    )
    ranked = ranked[:limit]
    if ranked:
        try:
            profile_rows = _data(
                client.table("user_profiles")
                .select("email,avatar_url")
                .in_(
                    "email",
                    [contributor["email"].casefold() for contributor in ranked],
                )
                .execute()
            )
        except Exception:
            logger.exception("Could not load contributor avatar URLs from Supabase")
            profile_rows = []
        avatar_urls = {
            str(profile.get("email") or "").casefold(): profile.get("avatar_url")
            for profile in profile_rows
            if profile.get("email")
        }
        for contributor in ranked:
            contributor["avatar_url"] = avatar_urls.get(
                contributor["email"].casefold()
            )
    return ranked
