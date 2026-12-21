"""Supabase-backed shared note requests and user notifications."""

from services.storage_service import _client


REQUESTS_TABLE = "note_requests"
NOTIFICATIONS_TABLE = "user_notifications"
PAGE_SIZE = 1000


def _data(response):
    rows = getattr(response, "data", None)
    return rows if isinstance(rows, list) else []


def _normalized(value):
    return str(value or "").strip().casefold()


def _normalized_branch(value):
    branch = _normalized(value)
    return "cv" if branch in {"ce", "cv"} else branch


def _normalized_semester(value):
    semester = _normalized(value)
    parts = semester.split()
    if len(parts) == 2 and parts[0] in {"sem", "semester"}:
        return parts[1]
    return semester


def create_shared_note_request(request_data):
    """Persist a newly submitted request to the shared Supabase catalog."""
    return _data(
        _client().table(REQUESTS_TABLE)
        .insert(request_data)
        .execute()
    )


def list_open_note_requests(limit=6):
    """Return the newest open shared requests for the dashboard."""
    return _data(
        _client().table(REQUESTS_TABLE)
        .select(
            "id,local_request_id,user_id,requester_name,requester_email,"
            "subject_code,module_number,branch,semester,title,created_at"
        )
        .eq("status", "open")
        .order("created_at", desc=True)
        .limit(max(1, min(int(limit), 50)))
        .execute()
    )


def get_shared_note_request(request_id):
    """Return one open shared request by its Supabase ID."""
    rows = _data(
        _client().table(REQUESTS_TABLE)
        .select(
            "id,local_request_id,user_id,requester_name,requester_email,"
            "subject_code,module_number,branch,semester,title,status"
        )
        .eq("id", int(request_id))
        .eq("status", "open")
        .limit(1)
        .execute()
    )
    return rows[0] if rows else None


def fulfill_matching_note_requests(note, note_url):
    """Fulfill every open request matching an uploaded note.

    The database trigger created with the notification migration inserts one
    deduplicated notification for each successful status transition.
    """
    client = _client()
    matches = []
    offset = 0
    while True:
        page = _data(
            client.table(REQUESTS_TABLE)
            .select(
                "id,user_id,requester_name,requester_email,subject_code,"
                "module_number,branch,semester,status"
            )
            .eq("status", "open")
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
        )
        matches.extend(
            row for row in page
            if (
                _normalized(row.get("subject_code")) == _normalized(note.subject_code)
                and _normalized(row.get("module_number")) == _normalized(note.module_number)
                and _normalized_branch(row.get("branch")) == _normalized_branch(note.branch)
                and _normalized_semester(row.get("semester"))
                == _normalized_semester(note.semester)
            )
        )
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    fulfilled = []
    for row in matches:
        client.table(REQUESTS_TABLE).update(
            {
                "status": "fulfilled",
                "fulfilled_note_id": int(note.id),
                "fulfilled_note_url": note_url,
            }
        ).eq("id", row["id"]).eq("status", "open").execute()
        fulfilled.append(row)
    return fulfilled


def list_user_notifications(user_id, limit=15):
    """Return recent notifications and the unread count for a user."""
    user_id = str(user_id or "").strip()
    if not user_id:
        return [], 0
    client = _client()
    count_response = (
        client.table(NOTIFICATIONS_TABLE)
        .select("id", count="exact", head=True)
        .eq("user_id", user_id)
        .eq("is_read", False)
        .execute()
    )
    unread_count = int(getattr(count_response, "count", 0) or 0)
    rows = _data(
        client.table(NOTIFICATIONS_TABLE)
        .select("id,title,message,link_url,is_read,created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(max(1, min(int(limit), 50)))
        .execute()
    )
    return rows, unread_count


def create_user_notification(user_id, title, message, link_url):
    """Insert a notification for one Supabase account."""
    user_id = str(user_id or "").strip()
    if not user_id:
        raise ValueError("A valid notification recipient is required.")
    rows = _data(
        _client().table(NOTIFICATIONS_TABLE)
        .insert({
            "user_id": user_id,
            "title": str(title or "").strip(),
            "message": str(message or "").strip(),
            "link_url": str(link_url or "/").strip(),
        })
        .select("id")
        .execute()
    )
    if not rows:
        raise RuntimeError("Supabase did not confirm the notification insert.")
    return rows[0]


def mark_notification_read(notification_id, user_id):
    """Mark one notification as read, scoped to its owner."""
    user_id = str(user_id or "").strip()
    if not user_id:
        return False
    response = (
        _client().table(NOTIFICATIONS_TABLE)
        .update({"is_read": True})
        .eq("id", int(notification_id))
        .eq("user_id", user_id)
        .execute()
    )
    return bool(_data(response))
