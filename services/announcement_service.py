from services.storage_service import _client


def _normalized(value):
    return str(value or "").strip().casefold()


def _normalized_branch(value):
    branch = _normalized(value)
    return "cv" if branch in {"ce", "cv"} else branch


def _normalized_section(value):
    section = _normalized(value)
    if section.startswith("section "):
        section = section.removeprefix("section ").strip()
    return section


def list_class_announcements(branches, semester, section=None, limit=5):
    if not branches:
        return []

    branch_values = {_normalized_branch(branch) for branch in branches}
    semester_value = str(semester or "").strip()
    try:
        semester_value = str(int(semester_value))
    except (TypeError, ValueError):
        semester_value = _normalized(semester_value).replace("semester ", "").replace("sem ", "")
    section_value = _normalized_section(section)
    response = (
        _client()
        .table("announcements")
        .select(
            "id,branch,semester,target_branch,target_semester,target_section,"
            "message,created_at"
        )
        .order("created_at", desc=True)
        .limit(250)
        .execute()
    )
    rows = getattr(response, "data", None)
    if not isinstance(rows, list):
        raise TypeError("Supabase returned invalid announcements")

    matching = []
    for row in rows:
        target_branch = _normalized_branch(
            row.get("target_branch") or row.get("branch")
        )
        target_semester = row.get("target_semester")
        if "target_semester" not in row:
            target_semester = row.get("semester")
        target_section = _normalized_section(
            row.get("target_section") or "all"
        )
        if (
            target_branch not in {"", "all", "*"}
            and target_branch not in branch_values
        ):
            continue
        if (
            target_semester not in (None, "", 0)
            and str(target_semester).strip().lower()
            not in {semester_value, f"sem {semester_value}", f"semester {semester_value}"}
        ):
            continue
        if (
            target_section not in {"", "all", "*"}
            and section_value
            and target_section != section_value
        ):
            continue
        if target_section not in {"", "all", "*"} and not section_value:
            continue
        matching.append(row)
        if len(matching) >= max(1, min(int(limit), 50)):
            break
    return matching


def create_class_announcement(
    teacher_id,
    branch,
    semester,
    message,
    target_branch="all",
    target_semester=None,
    target_section="all",
):
    legacy_branch = (
        str(target_branch).strip().upper()
        if _normalized(target_branch) not in {"", "all", "*"}
        else str(branch or "ALL").strip().upper()
    )
    legacy_semester = int(target_semester or semester or 1)
    response = (
        _client()
        .table("announcements")
        .insert({
            "teacher_id": str(teacher_id),
            "branch": legacy_branch,
            "semester": legacy_semester,
            "message": message,
            "target_branch": (
                "all"
                if _normalized(target_branch) in {"", "all", "*"}
                else str(target_branch).strip().upper()
            ),
            "target_semester": (
                int(target_semester) if target_semester not in (None, "", "all") else None
            ),
            "target_section": (
                "all"
                if _normalized(target_section) in {"", "all", "*"}
                else _normalized_section(target_section).upper()
            ),
        })
        .execute()
    )
    return response.data[0] if response.data else None
