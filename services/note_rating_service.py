"""Supabase persistence and read helpers for community note ratings."""

import logging
from decimal import Decimal, ROUND_HALF_UP

from services.storage_service import _client


logger = logging.getLogger(__name__)
RATINGS_TABLE = "note_ratings"
NOTES_TABLE = "note_ai_cache"
PAGE_SIZE = 1000
NOTE_ID_BATCH_SIZE = 100


def _data(response):
    rows = getattr(response, "data", None)
    return rows if isinstance(rows, list) else []


def _average_rating(total, count):
    return float(
        (Decimal(total) / Decimal(count)).quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_UP,
        )
    )


def _normalized_note_ids(note_ids):
    normalized = set()
    for note_id in note_ids:
        try:
            note_id = int(note_id)
        except (TypeError, ValueError):
            continue
        if note_id > 0:
            normalized.add(note_id)
    return sorted(normalized)


def _rating_rows(client, note_ids):
    rows = []
    for start in range(0, len(note_ids), NOTE_ID_BATCH_SIZE):
        batch = note_ids[start:start + NOTE_ID_BATCH_SIZE]
        offset = 0
        while True:
            page = _data(
                client.table(RATINGS_TABLE)
                .select("note_id,user_id,rating")
                .in_("note_id", batch)
                .range(offset, offset + PAGE_SIZE - 1)
                .execute()
            )
            rows.extend(page)
            if len(page) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
    return rows


def _summarize_rows(rows, user_id=None):
    summaries = {}
    for row in rows:
        try:
            note_id = int(row.get("note_id"))
            rating = int(row.get("rating"))
        except (TypeError, ValueError):
            logger.warning("Skipped a note rating with an invalid note ID or score.")
            continue
        if note_id < 1 or not 1 <= rating <= 5:
            logger.warning("Skipped a note rating with an invalid note ID or score.")
            continue

        summary = summaries.setdefault(
            note_id,
            {
                "total": 0,
                "rating_count": 0,
                "user_rating": 0,
                "rating_breakdown": {score: 0 for score in range(1, 6)},
            },
        )
        summary["total"] += rating
        summary["rating_count"] += 1
        summary["rating_breakdown"][rating] += 1
        if user_id is not None and str(row.get("user_id") or "") == str(user_id):
            summary["user_rating"] = rating

    for summary in summaries.values():
        count = summary["rating_count"]
        summary["average_rating"] = _average_rating(summary["total"], count)
        del summary["total"]
    return summaries


def get_note_rating_summaries(note_ids, user_id=None):
    """Return aggregate ratings, falling back cleanly when the optional table is absent."""
    note_ids = _normalized_note_ids(note_ids)
    if not note_ids:
        return {}
    try:
        rows = _rating_rows(_client(), note_ids)
        return _summarize_rows(rows, user_id)
    except Exception as exc:
        logger.warning(
            "Optional Supabase note ratings read failed (%s).",
            type(exc).__name__,
        )
        return {}


def get_note_reviews(note_id):
    """Return all reviews for one note, newest first."""
    note_id = _normalized_note_ids([note_id])
    if not note_id:
        return []
    try:
        return _data(
            _client().table(RATINGS_TABLE)
            .select(
                "note_id,user_id,user_email,reviewer_name,rating,"
                "review_text,created_at"
            )
            .eq("note_id", note_id[0])
            .order("created_at", desc=True)
            .range(0, PAGE_SIZE - 1)
            .execute()
        )
    except Exception as exc:
        logger.warning(
            "Optional Supabase note reviews read failed (%s).",
            type(exc).__name__,
        )
        return []


def save_note_rating(
    note_id,
    user_id,
    user_email,
    rating,
    review_text="",
    reviewer_name="",
):
    """Upsert one user's review and return the updated aggregate for that note."""
    client = _client()
    client.table(RATINGS_TABLE).upsert(
        {
            "note_id": int(note_id),
            "user_id": str(user_id),
            "user_email": str(user_email or "").strip().lower() or None,
            "rating": int(rating),
            "review_text": str(review_text or "").strip()[:2000],
            "reviewer_name": str(reviewer_name or "").strip()[:100] or None,
        },
        on_conflict="note_id,user_id",
    ).execute()
    summaries = _summarize_rows(
        _rating_rows(client, [int(note_id)]),
        user_id,
    )
    return summaries.get(
        int(note_id),
        {
            "average_rating": 0,
            "rating_count": 0,
            "user_rating": int(rating),
            "rating_breakdown": {score: 0 for score in range(1, 6)},
        },
    )


def get_contributor_rating_summaries(contributors):
    """Return weighted rating averages for the supplied contributor records."""
    email_values = {}
    for contributor in contributors:
        if not isinstance(contributor, dict):
            continue
        email = str(contributor.get("email") or "").strip()
        if email:
            email_values[email.casefold()] = email
    emails = set(email_values)
    if not emails:
        return {}

    try:
        client = _client()
        note_ids_by_email = {}
        offset = 0
        while True:
            rows = _data(
                client.table(NOTES_TABLE)
                .select("note_id,uploader_email")
                .in_("uploader_email", [email_values[email] for email in sorted(emails)])
                .eq("is_active", True)
                .range(offset, offset + PAGE_SIZE - 1)
                .execute()
            )
            for row in rows:
                email = str(row.get("uploader_email") or "").strip().casefold()
                try:
                    note_id = int(row.get("note_id"))
                except (TypeError, ValueError):
                    continue
                if email in emails and note_id > 0:
                    note_ids_by_email.setdefault(email, set()).add(note_id)
            if len(rows) < PAGE_SIZE:
                break
            offset += PAGE_SIZE

        note_owner = {
            note_id: email
            for email, note_ids in note_ids_by_email.items()
            for note_id in note_ids
        }
        rows = _rating_rows(client, sorted(note_owner))
        totals = {}
        for row in rows:
            try:
                note_id = int(row.get("note_id"))
                rating = int(row.get("rating"))
            except (TypeError, ValueError):
                logger.warning("Skipped a contributor rating with an invalid score.")
                continue
            email = note_owner.get(note_id)
            if email and 1 <= rating <= 5:
                aggregate = totals.setdefault(email, [0, 0])
                aggregate[0] += rating
                aggregate[1] += 1

        return {
            email: {
                "average_rating": _average_rating(total, count),
                "rating_count": count,
            }
            for email, (total, count) in totals.items()
            if count
        }
    except Exception as exc:
        logger.warning(
            "Optional contributor note ratings read failed (%s).",
            type(exc).__name__,
        )
        return {}
