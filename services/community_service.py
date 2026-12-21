"""Shared Community feed reads from Supabase."""

import logging
from datetime import datetime
from types import SimpleNamespace

from services.storage_service import _service_role_client


logger = logging.getLogger(__name__)
PAGE_SIZE = 1000


def is_community_feed_configured():
    """Return whether service-role Supabase reads are available."""
    import os

    return bool(
        os.getenv("SUPABASE_URL")
        and os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    )


def _read_all_rows(client, table_name, columns, order_by=None, descending=True):
    rows = []
    offset = 0
    while True:
        query = client.table(table_name).select(columns)
        if order_by:
            query = query.order(order_by, desc=descending)
        response = query.range(offset, offset + PAGE_SIZE - 1).execute()
        page = getattr(response, "data", None)
        if not isinstance(page, list):
            raise TypeError(f"Supabase returned invalid {table_name} rows")
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE


def _as_datetime(value):
    if isinstance(value, datetime) or value is None:
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def list_community_posts():
    """Load every shared post and reply, with author profile details."""
    client = _service_role_client()
    post_rows = _read_all_rows(
        client,
        "community_posts",
        "id,branch,author_name,author_email,academic_year,content,image_url,"
        "likes_count,created_at",
        order_by="created_at",
    )
    logger.warning("Supabase community_posts rows returned: %d", len(post_rows))
    reply_rows = _read_all_rows(
        client,
        "community_replies",
        "id,post_id,author_name,author_email,academic_year,content,created_at",
        order_by="created_at",
        descending=False,
    )

    try:
        profile_rows = _read_all_rows(
            client,
            "user_profiles",
            "user_id,email,full_name,branch,semester",
        )
    except Exception:
        logger.exception(
            "Could not load Community author profiles; using stored author details"
        )
        profile_rows = []
    profiles = {
        str(row.get("email") or "").strip().casefold(): row
        for row in profile_rows
        if row.get("email")
    }

    replies_by_post = {}
    for row in reply_rows:
        profile = profiles.get(
            str(row.get("author_email") or "").strip().casefold(), {}
        )
        author_id = profile.get("user_id")
        reply = SimpleNamespace(
            id=row.get("id"),
            post_id=row.get("post_id"),
            user_id=None,
            content=row.get("content") or "",
            created_at=_as_datetime(row.get("created_at")),
            author=SimpleNamespace(
                id=author_id,
                auth_user_id=author_id,
                full_name=(
                    profile.get("full_name")
                    or row.get("author_name")
                    or "Community member"
                ),
                branch_code=profile.get("branch"),
                semester=profile.get("semester"),
                is_verified=False,
            ),
        )
        replies_by_post.setdefault(str(row.get("post_id")), []).append(reply)

    posts = []
    for row in post_rows:
        profile = profiles.get(
            str(row.get("author_email") or "").strip().casefold(), {}
        )
        author_id = profile.get("user_id")
        post_id = row.get("id")
        posts.append(
            SimpleNamespace(
                id=post_id,
                feed_id=f"supabase-{post_id}",
                is_remote_community_post=True,
                user_id=None,
                branch_code=row.get("branch") or profile.get("branch") or "",
                content=row.get("content") or "",
                image_path=row.get("image_url"),
                image_url=None,
                created_at=_as_datetime(row.get("created_at")),
                likes_count=max(0, int(row.get("likes_count") or 0)),
                author=SimpleNamespace(
                    id=author_id,
                    auth_user_id=author_id,
                    full_name=(
                        profile.get("full_name")
                        or row.get("author_name")
                        or "Community member"
                    ),
                    branch_code=profile.get("branch"),
                    semester=profile.get("semester"),
                    is_verified=False,
                ),
                replies=replies_by_post.get(str(post_id), []),
                likes=[],
            )
        )
    return posts


def insert_community_post(
    *,
    branch,
    author_name,
    author_email,
    academic_year,
    content,
    image_url,
    created_at,
):
    """Insert a shared post using the Supabase community_posts schema."""
    row = {
        "branch": branch,
        "author_name": author_name,
        "author_email": author_email,
        "academic_year": academic_year,
        "content": content,
        "image_url": image_url,
        "likes_count": 0,
        "created_at": created_at,
    }
    response = _service_role_client().table("community_posts").insert(row).execute()
    return response.data
