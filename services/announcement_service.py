from services.storage_service import _client


def list_class_announcements(branches, semester, limit=5):
    if not branches:
        return []

    response = (
        _client()
        .table("announcements")
        .select("id,branch,semester,message,created_at")
        .in_("branch", list(branches))
        .eq("semester", int(semester))
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return response.data or []


def create_class_announcement(teacher_id, branch, semester, message):
    response = (
        _client()
        .table("announcements")
        .insert({
            "teacher_id": str(teacher_id),
            "branch": branch,
            "semester": int(semester),
            "message": message,
        })
        .execute()
    )
    return response.data[0] if response.data else None
