# Flask application entry point for NoteVault pages, routes, and APIs.
# Changes here can affect accounts, notes, uploads, the dashboard, syllabus, and community features.

"""
NoteVault — Academic Notes Sharing Platform (RRCE)
Flask application for academic resources, syllabus tracking, and community contributions.
"""

import json
import os
import re
import secrets
import sqlite3
import traceback
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from functools import wraps
from io import BytesIO
from math import ceil
from threading import Lock
from time import monotonic
from types import SimpleNamespace

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    g,
    has_request_context,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Query, load_only, selectinload
from itsdangerous import BadSignature, URLSafeTimedSerializer

from curriculum import (
    BRANCHES_DATA,
    REQUEST_RESOURCE_TYPES,
    seed_curriculum_data,
    subject_catalog_data,
)
from branding import SITE_IMAGES
from models import (
    Announcement,
    Branch,
    CommunityLike,
    CommunityPost,
    CommunityReply,
    CommunityReply,
    Module,
    Note,
    NoteRequest,
    PersonalNote,
    Rating,
    Subject,
    SupabaseAuthSession,
    SyllabusDetail,
    SyllabusProgress,
    Upvote,
    User,
    db,
)
from services.auth_service import (
    SECTION_OPTIONS,
    academic_year_for_semester,
    clear_active_session,
    delete_supabase_user,
    delete_auth_session,
    exchange_oauth_code,
    get_active_session_info,
    get_user_profile,
    get_verified_profiles,
    get_user_from_access_token,
    list_student_profiles,
    save_user_profile,
    sign_in_with_password,
    sign_up_with_password,
    store_active_session,
    store_auth_session,
    start_google_oauth,
    update_user_avatar,
    update_auth_user_metadata,
    update_user_profile_admin,
    verify_email_token,
)
from services.note_repository import (
    count_active_notes,
    get_active_note_records,
    get_note_record,
    get_notes_for_uploader,
    get_notes_for_user_id,
    insert_note_record,
    remove_note_record,
    set_note_active,
    top_contributors as get_top_contributors,
    update_cached_content,
    find_cached_content,
    find_fallback_flashcards,
    save_fallback_flashcards,
)
from services.note_rating_service import (
    get_contributor_rating_summaries,
    get_note_rating_summaries,
    get_note_reviews,
    save_note_rating,
)
from services.note_request_service import (
    create_shared_note_request,
    create_user_notification,
    fulfill_matching_note_requests,
    get_shared_note_request,
    list_open_note_requests,
    list_user_notifications,
    mark_notification_read,
)
from services.announcement_service import (
    create_class_announcement,
    list_class_announcements,
)
from services.community_service import (
    insert_community_post as insert_shared_community_post,
    is_community_feed_configured,
    list_community_posts,
)
from services.moderation_service import (
    BLOCKED_MESSAGE,
    MAX_CONTENT_LENGTH,
    POST_RATE_LIMIT_MESSAGE,
    validate_community_content,
)
from services.storage_service import (
    MAX_AVATAR_FILE_SIZE_BYTES,
    MAX_UPLOAD_SIZE_BYTES,
    MAX_UPLOAD_SIZE_ERROR_MESSAGE,
    _service_role_client as supabase_admin_client,
    create_community_image_url,
    create_note_upload_url,
    create_pdf_url,
    delete_community_image,
    delete_pdf,
    download_pdf,
    log_note_activity,
    normalize_storage_path,
    upload_community_image,
    upload_avatar,
    verify_note_upload,
)
from services.ai_service import extract_document_text

# ==================================================
# 1. APPLICATION SETUP & CONFIGURATION
# ==================================================

load_dotenv()
# CONTROLS: Stores the absolute project folder path for this module.
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# CONTROLS: Stores the is vercel value for this module.
IS_VERCEL = bool(os.environ.get("VERCEL"))
# CONTROLS: Stores the secret key value for this module.
SECRET_KEY = (
    os.environ.get("NOTEVAULT_SECRET_KEY")
    or os.environ.get("SECRET_KEY")
    or "notevault-prod-static-key-2026"
)
# CONTROLS: Stores the configured database connection for this module.
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    # CONTROLS: Stores the configured database connection for this module.
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
if DATABASE_URL and DATABASE_URL.startswith("postgresql://"):
    # CONTROLS: Stores the configured database connection for this module.
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1,
    )
# CONTROLS: Stores the instance dir value for this module.
INSTANCE_DIR = "/tmp" if IS_VERCEL else os.path.join(BASE_DIR, "instance")
# CONTROLS: Stores the max file size bytes value for this module.
MAX_FILE_SIZE_BYTES = MAX_UPLOAD_SIZE_BYTES
# CONTROLS: Stores the semester options value for this module.
SEMESTER_OPTIONS = [f"Sem {number}" for number in range(1, 9)]
# CONTROLS: Stores the branch options value for this module.
BRANCH_OPTIONS = ("CSE", "ISE", "ECE", "AIML", "DS", "ME", "CV", "EEE")
# CONTROLS: Stores the resource types value for this module.
RESOURCE_TYPES = ("Study Notes", "PYQ Paper", "Lab Manual")
NOTE_TYPE_OPTIONS = (
    ("student_note", "Student Note"),
    ("faculty_note", "Faculty Note"),
    ("pyq", "PYQ"),
    ("handwritten", "Handwritten"),
    ("lab_manual", "Lab Manual"),
)
# CONTROLS: Stores the academic year options value for this module.
ACADEMIC_YEAR_OPTIONS = ("1st Year", "2nd Year", "3rd Year", "4th Year")
# CONTROLS: Stores the password special characters value for this module.
PASSWORD_SPECIAL_CHARACTERS = '!@#$%^&*(),.?":{}|<>_-+='
# CONTROLS: Stores the community branches value for this module.
COMMUNITY_BRANCHES = tuple(
    {
        "code": "CV" if branch["code"] == "CE" else branch["code"],
        "label": "Civil" if branch["code"] in {"CE", "CV"} else branch["code"],
    }
    for branch in BRANCHES_DATA
)
# CONTROLS: Stores the community branch codes value for this module.
COMMUNITY_BRANCH_CODES = {branch["code"] for branch in COMMUNITY_BRANCHES}


# CONTROLS: Converts branch input to a supported community branch code.
def normalize_community_branch(value):
    # CONTROLS: Stores the selected academic branch code for the normalize community branch workflow.
    branch_code = str(value or "").strip().upper()
    if branch_code == "CE":
        # CONTROLS: Stores the selected academic branch code for the normalize community branch workflow.
        branch_code = "CV"
    return branch_code if branch_code in COMMUNITY_BRANCH_CODES else None


def normalize_gender(value):
    return "girl" if str(value or "").strip().lower() == "girl" else "boy"


if not IS_VERCEL:
    os.makedirs(INSTANCE_DIR, exist_ok=True)

# CONTROLS: Stores the Flask application instance for this module.
app = Flask(__name__)
# CONTROLS: Stores the secret key value for this module.
app.secret_key = SECRET_KEY
# CONTROLS: Stores the sqlite database uri value for this module.
sqlite_database_uri = (
    "sqlite:////tmp/notevault.db"
    if IS_VERCEL
    else f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}"
)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SQLALCHEMY_DATABASE_URI=DATABASE_URL or sqlite_database_uri,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=MAX_FILE_SIZE_BYTES,
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    SESSION_COOKIE_PATH="/",
)

db.init_app(app)


@app.errorhandler(RequestEntityTooLarge)
def handle_request_entity_too_large(error):
    if request.path == "/upload":
        flash(MAX_UPLOAD_SIZE_ERROR_MESSAGE, "error")
        return redirect(url_for("upload_note"))
    if request.path == "/api/upload-url":
        return jsonify({"error": MAX_UPLOAD_SIZE_ERROR_MESSAGE}), 413
    return error

# CONTROLS: Stores the rate limit lock value for this module.
_RATE_LIMIT_LOCK = Lock()
# CONTROLS: Stores the rate limit buckets value for this module.
_RATE_LIMIT_BUCKETS = {}
# CONTROLS: Stores the rate limit last prune value for this module.
_RATE_LIMIT_LAST_PRUNE = 0.0
_NOTE_CATALOG_CACHE_LOCK = Lock()
_NOTE_CATALOG_CACHE = {}
_NOTE_CATALOG_CACHE_TTL = 30


def _cached_public_note_ids(cache_key, load_notes):
    now = monotonic()
    with _NOTE_CATALOG_CACHE_LOCK:
        cached = _NOTE_CATALOG_CACHE.get(cache_key)
        if cached and cached[0] > now:
            return list(cached[1]), None
        notes = list(load_notes())
        note_ids = [note.id for note in notes]
        _NOTE_CATALOG_CACHE[cache_key] = (
            monotonic() + _NOTE_CATALOG_CACHE_TTL,
            note_ids,
        )
        return note_ids, notes


def _clear_public_note_cache():
    with _NOTE_CATALOG_CACHE_LOCK:
        _NOTE_CATALOG_CACHE.clear()


def _note_from_catalog_record(record):
    if not isinstance(record, dict):
        return None
    try:
        note_id = int(record.get("note_id"))
    except (TypeError, ValueError):
        return None
    if note_id < 1:
        return None

    activity = record.get("activity") or {}
    file_path = normalize_storage_path(
        record.get("storage_path") or activity.get("file_path")
    )
    if not file_path.startswith("notes/"):
        return None
    uploader_name = str(
        record.get("uploader_name") or activity.get("user_name") or "Anonymous"
    ).strip()
    file_name = str(record.get("file_name") or os.path.basename(file_path)).strip()
    return SimpleNamespace(
        id=note_id,
        title=str(record.get("title") or activity.get("note_title") or file_name),
        description=str(record.get("description") or activity.get("description") or ""),
        module_id=None,
        user_id=activity.get("user_id"),
        uploader=SimpleNamespace(full_name=uploader_name),
        uploader_name=uploader_name,
        uploader_email=str(
            record.get("uploader_email") or activity.get("user_email") or ""
        ),
        uploader_role=str(record.get("uploader_role") or "student").casefold(),
        semester=str(record.get("semester") or activity.get("semester") or ""),
        branch=str(record.get("branch") or activity.get("branch") or ""),
        subject_code=str(
            record.get("subject_code") or activity.get("subject_code") or ""
        ),
        module_number=str(
            record.get("module_number") or activity.get("module") or "Full Syllabus"
        ),
        resource_type=str(record.get("resource_type") or "Study Notes"),
        exam_year=record.get("exam_year"),
        file_path=file_path,
        file_url="",
        original_filename=file_name,
        content_type=str(record.get("content_type") or "application/pdf"),
        file_size=int(record.get("file_size") or 0),
        file_hash=str(record.get("file_hash") or ""),
        page_count=int(record.get("page_count") or 0),
        upvotes=0,
        downloads=0,
        views=0,
        student_downloads=0,
        is_verified=True,
        is_teacher_verified=False,
        is_pinned=False,
        created_at=record.get("created_at"),
        is_remote_catalog_record=True,
    )


def _get_note_for_request(note_id):
    try:
        normalized_note_id = int(str(note_id).strip())
    except (TypeError, ValueError):
        return None
    if normalized_note_id < 1:
        return None

    try:
        note = db.session.get(Note, normalized_note_id)
    except Exception:
        db.session.rollback()
        app.logger.exception(
            "Could not load note %s from the application database",
            normalized_note_id,
        )
        note = None
    if note:
        return note

    try:
        for record in get_active_note_records():
            try:
                record_note_id = int(str(record.get("note_id", "")).strip())
            except (AttributeError, TypeError, ValueError):
                continue
            if record_note_id == normalized_note_id:
                return _note_from_catalog_record(record)
    except Exception:
        app.logger.exception(
            "Could not load note %s from the Supabase catalog",
            normalized_note_id,
        )
    return None


# CONTROLS: Return seconds until retry is allowed, or None when under the limit.
def consume_rate_limit(scope, identity, limit, window_seconds):
    """Return seconds until retry is allowed, or None when under the limit."""
    if app.testing:
        return None

    global _RATE_LIMIT_LAST_PRUNE
    # CONTROLS: Stores the now value for the consume rate limit workflow.
    now = monotonic()
    # CONTROLS: Stores the key value for the consume rate limit workflow.
    key = (str(scope), str(identity))
    with _RATE_LIMIT_LOCK:
        # CONTROLS: Stores the bucket value for the consume rate limit workflow.
        bucket = _RATE_LIMIT_BUCKETS.setdefault(
            key,
            {"timestamps": deque(), "window": window_seconds},
        )
        # CONTROLS: Stores the timestamps value for the consume rate limit workflow.
        timestamps = bucket["timestamps"]
        while timestamps and now - timestamps[0] >= window_seconds:
            timestamps.popleft()
        if len(timestamps) >= limit:
            return max(1, ceil(window_seconds - (now - timestamps[0])))

        timestamps.append(now)
        if now - _RATE_LIMIT_LAST_PRUNE >= 60:
            for bucket_key, stored in list(_RATE_LIMIT_BUCKETS.items()):
                # CONTROLS: Stores the stored times value for the consume rate limit workflow.
                stored_times = stored["timestamps"]
                while stored_times and now - stored_times[0] >= stored["window"]:
                    stored_times.popleft()
                if not stored_times:
                    _RATE_LIMIT_BUCKETS.pop(bucket_key, None)
            # CONTROLS: Stores the rate limit last prune value for the consume rate limit workflow.
            _RATE_LIMIT_LAST_PRUNE = now

    return None


# CONTROLS: Reads the request IP address used for rate-limit checks.
def request_client_ip():
    return request.remote_addr or (
        request.access_route[0] if request.access_route else "unknown"
    )


@app.after_request
# CONTROLS: Adds browser cache headers to static files.
def cache_static_assets(response):
    if request.endpoint == "static":
        # CONTROLS: Stores the cache control value for the cache static assets workflow.
        response.headers["Cache-Control"] = (
            "public, max-age=86400, stale-while-revalidate=86400"
        )
    if (
        request.method == "POST"
        and response.status_code < 400
        and request.endpoint in {
            "upload_note",
            "delete_note",
            "moderate_note",
            "upvote_note",
        }
    ):
        _clear_public_note_cache()
    return response


# ==================================================
# 2. DATABASE INITIALIZATION & AUTO-SEED
# ==================================================


# CONTROLS: Upgrade the existing SQLite database without dropping user data.
def migrate_existing_schema():
    """Upgrade the existing SQLite database without dropping user data."""
    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:"):
        return
    # CONTROLS: Stores the database path value for the migrate existing schema workflow.
    database_path = os.path.join(INSTANCE_DIR, "notevault.db")
    with sqlite3.connect(database_path, timeout=30) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
            # CONTROLS: Stores the user columns value for the migrate existing schema workflow.
            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "academic_year" not in user_columns:
                connection.execute(
                    "ALTER TABLE users ADD COLUMN academic_year VARCHAR(20)"
                )
            if "auth_user_id" not in user_columns:
                connection.execute(
                    "ALTER TABLE users ADD COLUMN auth_user_id VARCHAR(36)"
                )
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_auth_user_id "
                    "ON users (auth_user_id)"
                )
            if "designation" not in user_columns:
                connection.execute(
                    "ALTER TABLE users ADD COLUMN designation VARCHAR(100)"
                )
            if "gender" not in user_columns:
                connection.execute(
                    "ALTER TABLE users ADD COLUMN gender VARCHAR(10) "
                    "NOT NULL DEFAULT 'boy'"
                )

            announcement_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='announcements'"
            ).fetchone()
            if announcement_table:
                announcement_columns = {
                    row[1]
                    for row in connection.execute("PRAGMA table_info(announcements)")
                }
                if "target_branch" not in announcement_columns:
                    connection.execute(
                        "ALTER TABLE announcements ADD COLUMN "
                        "target_branch VARCHAR(10) NOT NULL DEFAULT 'all'"
                    )
                    connection.execute(
                        "UPDATE announcements SET target_branch = branch"
                    )
                if "target_semester" not in announcement_columns:
                    connection.execute(
                        "ALTER TABLE announcements ADD COLUMN target_semester INTEGER"
                    )
                    connection.execute(
                        "UPDATE announcements SET target_semester = "
                        "CAST(REPLACE(REPLACE(semester, 'Semester ', ''), 'Sem ', '') AS INTEGER)"
                    )
                if "target_section" not in announcement_columns:
                    connection.execute(
                        "ALTER TABLE announcements ADD COLUMN "
                        "target_section VARCHAR(20) NOT NULL DEFAULT 'all'"
                    )

            # CONTROLS: Stores the user columns value for the migrate existing schema workflow.
            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "points" in user_columns:
                connection.execute("ALTER TABLE users DROP COLUMN points")


            # CONTROLS: Stores the note info value for the migrate existing schema workflow.
            note_info = list(connection.execute("PRAGMA table_info(notes)"))
            # CONTROLS: Stores the note columns value for the migrate existing schema workflow.
            note_columns = {row[1] for row in note_info}
            if "views" not in note_columns:
                connection.execute(
                    "ALTER TABLE notes ADD COLUMN views INTEGER NOT NULL DEFAULT 0"
                )
                note_columns.add("views")
            if "student_downloads" not in note_columns:
                connection.execute(
                    "ALTER TABLE notes ADD COLUMN "
                    "student_downloads INTEGER NOT NULL DEFAULT 0"
                )
                note_columns.add("student_downloads")
            # CONTROLS: Stores the module id info value for the migrate existing schema workflow.
            module_id_info = next((row for row in note_info if row[1] == "module_id"), None)
            # CONTROLS: Stores the module id is required value for the migrate existing schema workflow.
            module_id_is_required = bool(module_id_info and module_id_info[3])
            # CONTROLS: Stores the required columns value for the migrate existing schema workflow.
            required_columns = {
                "semester",
                "branch",
                "subject_code",
                "module_number",
                "resource_type",
                "exam_year",
                "upvotes",
                "downloads",
                "file_url",
                "content_type",
            }
            if required_columns.issubset(note_columns) and not module_id_is_required:
                if "is_teacher_verified" not in note_columns:
                    connection.execute(
                        "ALTER TABLE notes ADD COLUMN "
                        "is_teacher_verified BOOLEAN NOT NULL DEFAULT 0"
                    )
                if "is_pinned" not in note_columns:
                    connection.execute(
                        "ALTER TABLE notes ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT 0"
                    )
                connection.execute("COMMIT")
                return

            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='notes_migration'"
            ).fetchone():
                raise RuntimeError(
                    "A previous notes migration left a staging table; "
                    "back up the database and inspect notes_migration before retrying."
                )

            connection.execute(
                """
                CREATE TABLE notes_migration (
                    id INTEGER PRIMARY KEY,
                    title VARCHAR(200) NOT NULL,
                    description TEXT,
                    module_id INTEGER REFERENCES modules(id),
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    uploader_role VARCHAR(20) NOT NULL DEFAULT 'student',
                    semester VARCHAR(10) NOT NULL DEFAULT 'Sem 1',
                    branch VARCHAR(10) NOT NULL DEFAULT 'CSE',
                    subject_code VARCHAR(20) NOT NULL DEFAULT '',
                    module_number VARCHAR(30) NOT NULL DEFAULT 'Full Syllabus',
                    resource_type VARCHAR(30) NOT NULL DEFAULT 'Study Notes',
                    exam_year VARCHAR(4),
                    file_path VARCHAR(255) NOT NULL,
                    file_url VARCHAR(2048),
                    original_filename VARCHAR(255) NOT NULL,
                    content_type VARCHAR(100) NOT NULL DEFAULT 'application/pdf',
                    file_size INTEGER NOT NULL,
                    file_hash VARCHAR(64) NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    upvotes INTEGER NOT NULL DEFAULT 0,
                    downloads INTEGER NOT NULL DEFAULT 0,
                    views INTEGER NOT NULL DEFAULT 0,
                    student_downloads INTEGER NOT NULL DEFAULT 0,
                    is_verified BOOLEAN NOT NULL DEFAULT 1,
                    is_teacher_verified BOOLEAN NOT NULL DEFAULT 0,
                    is_pinned BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL
                )
                """
            )

            # CONTROLS: Stores the computed values value for the migrate existing schema workflow.
            computed_values = {
                "semester": (
                    "COALESCE((SELECT 'Sem ' || s.semester FROM modules m "
                    "JOIN subjects s ON s.id = m.subject_id WHERE m.id = n.module_id), 'Sem 1')"
                ),
                "branch": (
                    "COALESCE((SELECT CASE s.branch_code WHEN 'CE' THEN 'CV' "
                    "ELSE s.branch_code END FROM modules m JOIN subjects s "
                    "ON s.id = m.subject_id WHERE m.id = n.module_id), 'CSE')"
                ),
                "subject_code": (
                    "COALESCE((SELECT CASE WHEN instr(s.code, '-' || s.branch_code) > 0 "
                    "THEN substr(s.code, 1, instr(s.code, '-' || s.branch_code) - 1) "
                    "ELSE s.code END FROM modules m JOIN subjects s "
                    "ON s.id = m.subject_id WHERE m.id = n.module_id), '')"
                ),
                "module_number": (
                    "COALESCE((SELECT 'Module ' || m.module_number FROM modules m "
                    "WHERE m.id = n.module_id), 'Full Syllabus')"
                ),
                "resource_type": (
                    "CASE n.resource_type WHEN 'pyq' THEN 'PYQ Paper' "
                    "WHEN 'notes' THEN 'Study Notes' "
                    "WHEN 'important_questions' THEN 'Study Notes' "
                    "ELSE n.resource_type END"
                ),
                "exam_year": "NULL",
                "file_url": "NULL",
                "content_type": "'application/pdf'",
                "upvotes": "0",
                "downloads": "0",
            }
            # CONTROLS: Stores the destination columns value for the migrate existing schema workflow.
            destination_columns = (
                "id", "title", "description", "module_id", "user_id", "uploader_role",
                "semester", "branch", "subject_code", "module_number", "resource_type",
                "exam_year", "file_path", "file_url", "original_filename", "file_size",
                "content_type",
                "file_hash", "page_count", "upvotes", "downloads", "views",
                "student_downloads", "is_verified", "is_teacher_verified",
                "is_pinned", "created_at",
            )
            # CONTROLS: Stores the source expressions value for the migrate existing schema workflow.
            source_expressions = []
            for column in destination_columns:
                if column == "module_id" and module_id_is_required:
                    source_expressions.append("n.module_id")
                elif column in note_columns:
                    if column == "resource_type":
                        source_expressions.append(computed_values[column])
                    else:
                        source_expressions.append(f"n.{column}")
                elif column == "resource_type":
                    source_expressions.append("'Study Notes'")
                elif column == "is_teacher_verified":
                    source_expressions.append("0")
                elif column == "is_pinned":
                    source_expressions.append("0")
                elif column == "views":
                    source_expressions.append("0")
                elif column == "student_downloads":
                    source_expressions.append("0")
                elif column in computed_values:
                    source_expressions.append(computed_values[column])
                else:
                    raise RuntimeError(f"Cannot safely migrate missing note column: {column}")

            connection.execute(
                "INSERT INTO notes_migration ("
                + ", ".join(destination_columns)
                + ") SELECT "
                + ", ".join(source_expressions)
                + " FROM notes n"
            )
            connection.execute("DROP TABLE notes")
            connection.execute("ALTER TABLE notes_migration RENAME TO notes")
            connection.execute("CREATE INDEX IF NOT EXISTS ix_notes_module_id ON notes(module_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS ix_notes_user_id ON notes(user_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS ix_notes_file_hash ON notes(file_hash)")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS ix_notes_subject_code ON notes(subject_code)"
            )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
        finally:
            connection.execute("PRAGMA foreign_keys = ON")



with app.app_context():
    db.create_all()
    migrate_existing_schema()
    # CONTROLS: Stores the seeded branch codes value for this module.
    seeded_branch_codes = {branch.code for branch in Branch.query.all()}
    if not {branch["code"] for branch in BRANCHES_DATA}.issubset(seeded_branch_codes):
        app.logger.info("Seeding missing curriculum branches and subjects...")
        seed_curriculum_data()


@app.cli.command("init-db")
# CONTROLS: CLI helper to recreate and seed the database.
def init_db_command():
    """CLI helper to recreate and seed the database."""
    db.drop_all()
    db.create_all()
    seed_curriculum_data()
    print("Database tables created and RRCE curriculum seeded successfully!")


# ==================================================
# 3. PDF VALIDATION HELPER
# ==================================================


# ==================================================
# 4. AUTHENTICATION & HELPERS
# ==================================================

# CONTROLS: Returns the student account associated with the current browser session.
def get_current_user():
    """Build the current user from the signed session, migrating legacy sessions once."""
    if getattr(g, "_current_user_loaded", False):
        return g._current_user

    if not session.get("user_id"):
        restore_auth_session_from_cookie()
    # CONTROLS: Stores the student account identifier for the get current user workflow.
    user_id = session.get("user_id")
    # CONTROLS: Stores the account email address for the get current user workflow.
    email = str(session.get("email") or "").strip().lower()

    # CONTROLS: Stores the local user id value for the get current user workflow.
    local_user_id = session.get("local_user_id")

    if user_id and email and not local_user_id:
        # CONTROLS: Stores the signed-in identity details for the get current user workflow.
        identity = auth_identity_from_cookie()
        if identity and identity["user_id"] == str(user_id):
            # CONTROLS: Stores the local user id value for the get current user workflow.
            local_user_id = identity.get("local_user_id")
            for key in (
                "full_name",
                "branch",
                "semester",
                "section",
                "role",
                "designation",
                "academic_year",
            ):
                if key not in session and identity.get(key) is not None:
                    # CONTROLS: Stores the stored value value for the get current user workflow.
                    session[key] = identity[key]
            if local_user_id:
                # CONTROLS: Stores the local user id value for the get current user workflow.
                session["local_user_id"] = local_user_id

    if user_id and email and local_user_id:
        # CONTROLS: Stores the selected academic branch code for the get current user workflow.
        branch_code = normalize_community_branch(session.get("branch"))
        # CONTROLS: Stores the semester value for the get current user workflow.
        semester = parse_semester_number(session.get("semester")) or 1
        # CONTROLS: Stores the user value for the get current user workflow.
        user = SimpleNamespace(
            id=int(local_user_id),
            auth_user_id=None if str(user_id).isdecimal() else str(user_id),
            full_name=str(session.get("full_name") or "").strip()[:100],
            email=email,
            role=session.get("role") or "student",
            designation=session.get("designation"),
            branch=session.get("branch"),
            branch_code="CE" if branch_code == "CV" else branch_code,
            semester=semester,
            section=session.get("section"),
            academic_year=session.get("academic_year"),
            gender=normalize_gender(session.get("gender")),
        )
    elif user_id and email:
        # Older signed identities predate local_user_id; resolve and persist it once.
        # CONTROLS: Stores the user value for the get current user workflow.
        user = _resolve_local_user(user_id, email)
        if user:
            # CONTROLS: Stores the legacy profile value for the get current user workflow.
            legacy_profile = {
                key: session.get(key)
                for key in (
                    "full_name",
                    "branch",
                    "semester",
                    "section",
                    "academic_year",
                    "role",
                )
            }
            set_authenticated_session(
                user,
                email,
                supabase_user_id=None if str(user_id).isdecimal() else str(user_id),
            )
            for key, value in legacy_profile.items():
                if value is not None:
                    # CONTROLS: Stores the stored value value for the get current user workflow.
                    session[key] = value
    else:
        # CONTROLS: Stores the signed-in identity details for the get current user workflow.
        identity = signed_identity_from_cookies()
        # CONTROLS: Stores the user value for the get current user workflow.
        user = (
            _resolve_local_user(identity["user_id"], identity["email"])
            if identity
            else None
        )
        if user and identity:
            set_authenticated_session(user, identity["email"])

    # CONTROLS: Stores the current user value for the get current user workflow.
    g._current_user = user
    # CONTROLS: Stores the current user loaded value for the get current user workflow.
    g._current_user_loaded = True
    return user


def _activity_user_value(user, name):
    if isinstance(user, dict):
        return user.get(name)
    return getattr(user, name, None) if user is not None else None


def log_user_activity(user, action, details=""):
    """Best-effort activity logging that never interrupts the user request."""
    try:
        session_user_id = session.get("user_id") if has_request_context() else None
        user_id = (
            _activity_user_value(user, "auth_user_id")
            or _activity_user_value(user, "user_id")
            or session_user_id
            or _activity_user_value(user, "id")
        )
        email = str(
            _activity_user_value(user, "email")
            or (session.get("email") if has_request_context() else "")
            or ""
        ).strip().lower()[:120]
        if not user_id or not email:
            app.logger.warning(
                "Skipped user activity logging for %s because identity is incomplete",
                str(action)[:80],
            )
            return

        role = str(
            _activity_user_value(user, "role")
            or (session.get("role") if has_request_context() else "")
            or "student"
        ).strip().lower()
        if role not in {"student", "teacher"}:
            role = "student"
        user_name = str(
            _activity_user_value(user, "full_name")
            or _activity_user_value(user, "user_name")
            or _activity_user_value(user, "name")
            or (session.get("full_name") if has_request_context() else "")
            or ""
        ).strip()[:100]
        activity = {
            "user_id": str(user_id),
            "user_email": email,
            "user_name": user_name,
            "role": role,
            "action": str(action or "").strip().lower()[:80],
            "details": str(details or "").strip()[:500],
        }
        supabase_admin_client().table("user_activity").insert(activity).execute()
    except Exception:
        app.logger.exception(
            "Could not log user activity for action %s",
            str(action or "")[:80],
        )


ACTIVITY_ADMIN_EMAIL = "shashankshashank28271@gmail.com"
ACTIVITY_QUERY_PAGE_SIZE = 1000


def _fetch_supabase_rows(table_name, columns, user_id=None, order_by=None):
    rows = []
    offset = 0
    while True:
        query = supabase_admin_client().table(table_name).select(columns)
        if user_id is not None:
            query = query.eq("user_id", str(user_id))
        if order_by:
            query = query.order(order_by, desc=True)
        page = query.range(
            offset,
            offset + ACTIVITY_QUERY_PAGE_SIZE - 1,
        ).execute()
        page_rows = getattr(page, "data", None)
        if not isinstance(page_rows, list):
            raise TypeError(f"Supabase returned invalid {table_name} rows")
        rows.extend(page_rows)
        if len(page_rows) < ACTIVITY_QUERY_PAGE_SIZE:
            break
        offset += ACTIVITY_QUERY_PAGE_SIZE
    return rows


def _user_value(user, name, default=None):
    if isinstance(user, dict):
        return user.get(name, default)
    return getattr(user, name, default) if user is not None else default


def _is_admin_user(user, profile=None):
    email = str(_user_value(user, "email") or session.get("email") or "")
    if email.strip().casefold() == ACTIVITY_ADMIN_EMAIL:
        return True
    user_role = str(_user_value(user, "role") or "").strip().casefold()
    if user_role == "admin":
        return True
    if user_role in {"student", "teacher"}:
        return False
    profile = profile or {}
    if not profile:
        user_id = _user_value(user, "auth_user_id") or session.get("user_id")
        if user_id and not str(user_id).isdecimal():
            try:
                profile = get_user_profile(user_id, email) or {}
            except Exception:
                app.logger.exception("Could not verify the administrator profile")
                return False
    return str(profile.get("role") or "").strip().casefold() == "admin"


def _is_approved_teacher(user, profile=None):
    if _is_admin_user(user, profile):
        return True
    user_role = str(_user_value(user, "role") or "").strip().casefold()
    teacher_status = str(
        _user_value(user, "teacher_status") or ""
    ).strip().casefold()
    if user_role == "teacher" and teacher_status == "approved":
        return True
    user_id = _user_value(user, "auth_user_id") or session.get("user_id")
    email = _user_value(user, "email") or session.get("email")
    if not user_id or str(user_id).isdecimal():
        return False
    try:
        profile = profile or get_user_profile(user_id, email) or {}
    except Exception:
        app.logger.exception("Could not verify teacher approval")
        return False
    return (
        str(profile.get("role") or "").strip().casefold() == "teacher"
        and str(profile.get("teacher_status") or "").strip().casefold()
        == "approved"
    )


def _require_activity_admin():
    user = get_current_user()
    if not _is_admin_user(user):
        abort(403)


def _uses_supabase_announcements():
    return bool(
        os.getenv("SUPABASE_URL")
        and (
            os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            or os.getenv("SUPABASE_KEY")
        )
    )


# CONTROLS: Check the signed Flask session without resolving the local user record.
def has_authenticated_session():
    """Check the signed Flask session without resolving the local user record."""
    if not session.get("user_id"):
        restore_auth_session_from_cookie()
    return bool(
        session.get("user_id")
        and session.get("email")
        and not has_pending_onboarding_session()
    )


# CONTROLS: Resolves local user for the current NoteVault workflow.
def _resolve_local_user(user_id, email):
    if isinstance(user_id, int) or (
        isinstance(user_id, str) and user_id.isdecimal()
    ):
        # CONTROLS: Stores the user value for the resolve local user workflow.
        user = db.session.get(User, int(user_id))
        if user and (not email or user.email.strip().lower() == email):
            return user
        return None

    if not isinstance(user_id, str) or not user_id or not email:
        return None
    # CONTROLS: Stores the user value for the resolve local user workflow.
    user = User.query.filter_by(auth_user_id=user_id).first()
    if user and user.email.strip().lower() == email:
        return user
    # CONTROLS: Stores the user value for the resolve local user workflow.
    user = User.query.filter_by(email=email).first()
    if user and (
        not user.auth_user_id or user.auth_user_id == user_id
    ):
        return user
    return None


# CONTROLS: Checks whether pending onboarding session is true for the current request.
def has_pending_onboarding_session():
    # CONTROLS: Stores the student account identifier for the has pending onboarding session workflow.
    user_id = session.get("user_id")
    return bool(
        isinstance(user_id, str)
        and user_id
        and not user_id.isdecimal()
        and session.get("email")
        and not session.get("logged_in")
        and not session.get("branch")
        and not auth_identity_from_cookie()
    )


# CONTROLS: Reads the semester number from a form or profile value.
def parse_semester_number(raw_value):
    # CONTROLS: Stores the match value for the parse semester number workflow.
    match = re.fullmatch(r"(?:SEM(?:ESTER)?\s*)?([1-8])", str(raw_value or "").strip(), re.I)
    return int(match.group(1)) if match else None



# CONTROLS: Formats a semester value for display on the website.
def semester_label(raw_value):
    # CONTROLS: Stores the number value for the semester label workflow.
    number = parse_semester_number(raw_value)
    return f"Sem {number}" if number else None


# CONTROLS: Converts branch input to the code used by the curriculum.
def normalize_branch(raw_value):
    # CONTROLS: Stores the branch value for the normalize branch workflow.
    branch = str(raw_value or "").strip().upper()
    return branch if branch in BRANCH_OPTIONS else None



# CONTROLS: Maps a community branch to the curriculum branch code.
def curriculum_branch_code(branch):
    return "CE" if branch == "CV" else branch


# CONTROLS: Normalizes a subject code for curriculum lookups.
def base_subject_code(code, branch_code=None):
    # CONTROLS: Stores the code value for the base subject code workflow.
    code = str(code or "").strip().upper()
    # CONTROLS: Stores the suffixes value for the base subject code workflow.
    suffixes = {branch_code, "CE" if branch_code == "CV" else branch_code}
    for suffix in suffixes:
        if suffix and code.endswith(f"-{suffix}"):
            return code[: -(len(suffix) + 1)]
    return code



# CONTROLS: Builds the subject choices used by academic forms.
def curriculum_subject_catalog():
    """Return curriculum subject choices for the branch/semester selectors."""
    return subject_catalog_data()



# CONTROLS: Returns subject choices for the selected branch and semester.
def subject_choices_for(catalog, branch=None, semester=None):
    # CONTROLS: Stores the branches value for the subject choices for workflow.
    branches = (branch,) if branch else BRANCH_OPTIONS
    # CONTROLS: Stores the choices value for the subject choices for workflow.
    choices = []
    # CONTROLS: Stores the seen codes value for the subject choices for workflow.
    seen_codes = set()
    for branch_code in branches:
        # CONTROLS: Stores the branch catalog value for the subject choices for workflow.
        branch_catalog = catalog.get(branch_code, {})
        # CONTROLS: Stores the semesters value for the subject choices for workflow.
        semesters = (semester,) if semester else SEMESTER_OPTIONS
        for semester_label_value in semesters:
            for subject in branch_catalog.get(semester_label_value, []):
                if subject["code"] not in seen_codes:
                    choices.append(subject)
                    seen_codes.add(subject["code"])
    return choices


# CONTROLS: Normalizes civil engineering aliases used by notes and profiles.
def note_branch_code(raw_value):
    if not isinstance(raw_value, str):
        raw_value = getattr(raw_value, "code", raw_value)
    branch = str(raw_value or "").strip().upper()
    if branch == "CE":
        return "CV"
    return normalize_branch(branch)


# CONTROLS: Matches notes to a branch and, optionally, that branch's shared subjects.
def note_branch_filter(branch, subject_catalog=None, include_shared_subjects=False):
    branch = note_branch_code(branch)
    if not branch:
        return None

    branch_aliases = ("CV", "CE") if branch == "CV" else (branch,)
    branch_predicate = Note.branch.in_(branch_aliases)
    if not include_shared_subjects:
        return branch_predicate

    if subject_catalog is None:
        subject_catalog = curriculum_subject_catalog()

    curriculum_branch = curriculum_branch_code(branch)
    own_catalog = subject_catalog.get(branch) or subject_catalog.get(curriculum_branch, {})
    own_subject_codes = set()
    own_subject_names = set()
    for subjects in own_catalog.values():
        for subject in subjects:
            code = base_subject_code(subject.get("code"), curriculum_branch)
            name = normalize_subject_name(subject.get("name"))
            if code:
                own_subject_codes.add(code)
            if name:
                own_subject_names.add(name)

    shared_subject_codes = set(own_subject_codes)
    for other_branch, semesters in subject_catalog.items():
        normalized_other_branch = note_branch_code(other_branch) or str(other_branch).upper()
        if normalized_other_branch == branch:
            continue
        other_curriculum_branch = curriculum_branch_code(normalized_other_branch)
        for subjects in semesters.values():
            for subject in subjects:
                code = base_subject_code(
                    subject.get("code"),
                    other_curriculum_branch,
                )
                name = normalize_subject_name(subject.get("name"))
                if code and (code in own_subject_codes or name in own_subject_names):
                    shared_subject_codes.add(code)

    if not shared_subject_codes:
        return branch_predicate
    return or_(
        branch_predicate,
        Note.subject_code.in_(sorted(shared_subject_codes)),
    )


# CONTROLS: Normalizes subject names so shared courses match across branches.
def normalize_subject_name(name):
    name = str(name or "").upper().replace("&", " AND ")
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", name).split())


def matching_curriculum_subject_codes(subject_code, subject_catalog, preferred_branch=None):
    target_subject = None
    target_branch = None
    branches = list(subject_catalog)
    if preferred_branch in branches:
        branches.remove(preferred_branch)
        branches.insert(0, preferred_branch)

    for branch in branches:
        for subjects in subject_catalog.get(branch, {}).values():
            target_subject = next(
                (subject for subject in subjects if subject.get("code") == subject_code),
                None,
            )
            if target_subject:
                target_branch = branch
                break
        if target_subject:
            break
    if not target_subject:
        return {subject_code}

    target_code = base_subject_code(
        target_subject.get("code"),
        curriculum_branch_code(note_branch_code(target_branch)),
    )
    target_name = normalize_subject_name(target_subject.get("name"))
    matching_codes = set()
    for branch, semesters in subject_catalog.items():
        curriculum_branch = curriculum_branch_code(note_branch_code(branch))
        for subjects in semesters.values():
            for subject in subjects:
                code = base_subject_code(subject.get("code"), curriculum_branch)
                name = normalize_subject_name(subject.get("name"))
                if (target_code and code == target_code) or (target_name and name == target_name):
                    matching_codes.add(subject.get("code"))
    return matching_codes or {subject_code}



# CONTROLS: Converts a submitted resource type to a supported value.
def normalize_resource_type(raw_value):
    # CONTROLS: Stores the value value for the normalize resource type workflow.
    value = str(raw_value or "").strip()
    # CONTROLS: Stores the legacy map value for the normalize resource type workflow.
    legacy_map = {
        "notes": "Study Notes",
        "pyq": "PYQ Paper",
        "important_questions": "Study Notes",
    }
    # CONTROLS: Stores the value value for the normalize resource type workflow.
    value = legacy_map.get(value.lower(), value)
    return value if value in RESOURCE_TYPES else None


def normalize_note_type(raw_value):
    value = str(raw_value or "").strip().casefold().replace("-", " ").replace("_", " ")
    aliases = {
        "student": "student_note",
        "student note": "student_note",
        "faculty": "faculty_note",
        "faculty note": "faculty_note",
        "teacher note": "faculty_note",
        "pyq": "pyq",
        "pyq paper": "pyq",
        "previous year question": "pyq",
        "previous year questions": "pyq",
        "handwritten": "handwritten",
        "handwritten note": "handwritten",
        "lab": "lab_manual",
        "lab manual": "lab_manual",
    }
    normalized = aliases.get(value, value.replace(" ", "_"))
    valid_types = {option[0] for option in NOTE_TYPE_OPTIONS}
    return normalized if normalized in valid_types else ""



# CONTROLS: Prepares a safe storage error message without exposing configured secrets.
def storage_error_reason(error, max_length=300):
    # CONTROLS: Stores the reason value for the storage error reason workflow.
    reason = str(error).strip() or type(error).__name__
    for variable in ("SUPABASE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        # CONTROLS: Stores the secret value for the storage error reason workflow.
        secret = os.getenv(variable)
        if secret:
            # CONTROLS: Stores the reason value for the storage error reason workflow.
            reason = reason.replace(secret, "[redacted]")
    reason = " ".join(reason.split())
    return reason if max_length is None else reason[:max_length]



# CONTROLS: Creates and caches a fresh signed URL for viewing a stored note.
def resolve_note_pdf_url(note):
    # CONTROLS: Stores the temporary Supabase upload URL for the resolve note pdf url workflow.
    signed_url = create_pdf_url(note.file_path)
    if note.file_url != signed_url:
        # CONTROLS: Stores the file url value for the resolve note pdf url workflow.
        note.file_url = signed_url
        db.session.commit()
    return signed_url


# CONTROLS: Loads the current contributor ranking for the Dashboard.
def contributor_data():
    try:
        # CONTROLS: Stores the ranked list of note contributors for the contributor data workflow.
        contributors = get_top_contributors(limit=3)
        if not isinstance(contributors, list):
            raise TypeError("Top contributors query did not return a list")
        contributors = [
            {
                key: value
                for key, value in contributor.items()
                if key.casefold() not in {"email", "user_email", "uploader_email"}
            }
            for contributor in contributors
            if isinstance(contributor, dict)
        ]
        return contributors, None
    except Exception:
        app.logger.exception("Could not load active NoteVault contributors from Supabase")
        return [], "Top contributors are temporarily unavailable."


# CONTROLS: Resolves the stable Supabase identity used for note ratings.
def note_rating_user_id(user):
    if isinstance(user, dict):
        auth_user_id = user.get("auth_user_id")
    else:
        auth_user_id = getattr(user, "auth_user_id", None)
    return str(auth_user_id or session.get("user_id") or "")


# CONTROLS: Loads optional Supabase rating summaries without blocking page rendering.
def note_rating_summaries(note_ids, user):
    normalized_note_ids = set()
    for note_id in note_ids:
        try:
            note_id = int(note_id)
        except (TypeError, ValueError):
            continue
        if note_id > 0:
            normalized_note_ids.add(note_id)
    if not normalized_note_ids:
        return {}

    summaries = {
        note_id: {
            "average_rating": 0.0,
            "rating_count": 0,
            "user_rating": 0,
        }
        for note_id in normalized_note_ids
    }
    local_user_id = user.get("id") if isinstance(user, dict) else getattr(user, "id", None)
    try:
        note_ids = sorted(normalized_note_ids)
        for start in range(0, len(note_ids), 500):
            rows = (
                db.session.query(
                    Rating.note_id,
                    func.avg(Rating.score).label("average_rating"),
                    func.count(Rating.id).label("rating_count"),
                    func.max(
                        case(
                            (Rating.user_id == local_user_id, Rating.score),
                            else_=0,
                        )
                    ).label("user_rating"),
                )
                .filter(Rating.note_id.in_(note_ids[start:start + 500]))
                .group_by(Rating.note_id)
                .all()
            )
            for row in rows:
                summaries[row.note_id] = {
                    "average_rating": round(float(row.average_rating or 0), 1),
                    "rating_count": int(row.rating_count or 0),
                    "user_rating": int(row.user_rating or 0),
                }
    except Exception:
        app.logger.exception("Could not load local note rating summaries")
        db.session.rollback()

    try:
        summaries.update(
            get_note_rating_summaries(
                normalized_note_ids,
                note_rating_user_id(user),
            )
        )
    except Exception:
        app.logger.exception("Could not load optional note rating summaries")
    return summaries


def current_device_label():
    user_agent = request.user_agent
    raw_browser = (user_agent.browser or "").strip().lower()
    browser_names = {
        "chrome": "Chrome",
        "chromium": "Chromium",
        "edge": "Edge",
        "firefox": "Firefox",
        "safari": "Safari",
        "opera": "Opera",
    }
    browser = browser_names.get(raw_browser, raw_browser.title() or "Browser")
    raw_platform = (user_agent.platform or "").strip().lower()
    platform_names = {
        "android": "Android",
        "iphone": "iOS",
        "ipad": "iPadOS",
        "macos": "macOS",
        "windows": "Windows",
        "linux": "Linux",
    }
    platform = platform_names.get(raw_platform, raw_platform.title() or "Device")
    mobile = any(
        marker in user_agent.string.lower()
        for marker in ("mobile", "iphone", "ipad", "android")
    )
    return f"{browser} on {platform}{' (Mobile)' if mobile else ''}"[:100]


def persist_device_session(user_id, token, device_info, last_login_at):
    try:
        return store_active_session(
            user_id,
            token,
            device_info,
            last_login_at,
        )
    except Exception:
        app.logger.exception("Could not save the active device session")
        return False


def verify_active_device_session():
    if getattr(g, "_active_device_session_checked", False):
        return getattr(g, "_active_device_session_valid", True)

    user_id = str(session.get("user_id") or "")
    if not user_id or user_id.isdecimal():
        return True

    try:
        active_session = get_active_session_info(user_id)
    except Exception:
        app.logger.exception("Could not verify the active device session")
        g._active_device_session_unavailable = True
        return False

    g._active_device_session_info = active_session
    if not active_session:
        g._active_device_session_checked = True
        g._active_device_session_valid = True
        return True

    stored_token = active_session.get("active_session_token")
    session_token = session.get("device_session_token")
    if stored_token:
        valid = (
            isinstance(session_token, str)
            and secrets.compare_digest(session_token, str(stored_token))
        )
    elif session_token:
        valid = False
    else:
        session_token = secrets.token_urlsafe(32)
        device_info = current_device_label()
        last_login_at = datetime.now(timezone.utc).isoformat()
        if persist_device_session(
            user_id,
            session_token,
            device_info,
            last_login_at,
        ):
            session["device_session_token"] = session_token
            session["active_device_info"] = device_info
            session["last_login_at"] = last_login_at
            g._active_device_session_info = {
                "user_id": user_id,
                "active_session_token": session_token,
                "active_device_info": device_info,
                "last_login_at": last_login_at,
            }
            valid = True
        else:
            g._active_device_session_unavailable = True
            valid = False

    g._active_device_session_checked = True
    g._active_device_session_valid = valid
    return valid


# CONTROLS: Enforce authentication on protected routes.
def login_required(f):
    """Enforce authentication on protected routes."""
    @wraps(f)
    # CONTROLS: Checks authentication before allowing access to a protected page.
    def decorated_function(*args, **kwargs):
        if not session.get("user_id"):
            restore_auth_session_from_cookie()
        if not has_authenticated_session():
            if signed_identity_from_cookies() and get_current_user():
                pass
            elif has_pending_onboarding_session() or signed_identity_from_cookies():
                return redirect(url_for("onboarding"))
            else:
                flash("Please sign in to continue.", "error")
                return redirect(url_for("login", next=request.path))
        if not verify_active_device_session():
            if getattr(g, "_active_device_session_unavailable", False):
                return (
                    "We could not verify your active device. Please try again shortly.",
                    503,
                )
            session.clear()
            flash(
                "You were logged out because your account was signed in on another device.",
                "error",
            )
            response = redirect(url_for("login"))
            return clear_auth_cookie(clear_signed_identity_cookies(response))
        return f(*args, **kwargs)
    return decorated_function


@app.context_processor
# CONTROLS: Make current_user and is_authenticated available across all templates.
def inject_user_context():
    """Make current_user and is_authenticated available across all templates."""
    # CONTROLS: Stores the user value for the inject user context workflow.
    user = g._current_user if getattr(g, "_current_user_loaded", False) else None
    return {
        "current_user": user,
        "is_authenticated": has_authenticated_session(),
        "images": SITE_IMAGES,
    }


@app.template_filter("relative_time")
# CONTROLS: Formats a timestamp as a relative age such as minutes or days ago.
def relative_time(value):
    if not value:
        return ""
    if value.tzinfo is None:
        # CONTROLS: Stores the value value for the relative time workflow.
        value = value.replace(tzinfo=timezone.utc)
    # CONTROLS: Stores the elapsed value for the relative time workflow.
    elapsed = max(0, int((datetime.now(timezone.utc) - value).total_seconds()))
    if elapsed < 60:
        return f"{elapsed}s ago"
    if elapsed < 3600:
        return f"{elapsed // 60}m ago"
    if elapsed < 86400:
        return f"{elapsed // 3600}h ago"
    if elapsed < 2_592_000:
        return f"{elapsed // 86400}d ago"
    if elapsed < 31_536_000:
        return f"{elapsed // 2_592_000}mo ago"
    return f"{elapsed // 31_536_000}y ago"


@app.template_filter("community_branch")
# CONTROLS: Returns the readable name for a community branch.
def community_branch_label(branch_code):
    if branch_code in {"CV", "CE"}:
        return "Civil"
    return branch_code or "Branch"



@app.template_filter("initials")
# CONTROLS: Creates the initials shown when a student has no avatar image.
def user_initials(full_name):
    return "".join(
        name[0] for name in str(full_name or "").split()[:2]
    ).upper() or "?"



# CONTROLS: Reads a requested value from a Supabase authentication response.
def auth_response_value(response, key):
    if isinstance(response, dict):
        return response.get(key)
    return getattr(response, key, None)



# CONTROLS: Converts an authentication error into a safe message for the user.
def auth_error_message(error):
    # CONTROLS: Stores the message value for the auth error message workflow.
    message = str(error).strip() or type(error).__name__
    for variable in (
        "NOTEVAULT_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_ANON_KEY",
        "SUPABASE_KEY",
    ):
        # CONTROLS: Stores the secret value for the auth error message workflow.
        secret = os.getenv(variable)
        if secret:
            # CONTROLS: Stores the message value for the auth error message workflow.
            message = message.replace(secret, "[redacted]")
    # CONTROLS: Stores the message value for the auth error message workflow.
    message = re.sub(
        r"(?i)\b(access_token|refresh_token|code_verifier|auth_code|token_hash)"
        r"([=:]\s*)[^\s&,\"']+",
        r"\1\2[redacted]",
        message,
    )
    # CONTROLS: Stores the message value for the auth error message workflow.
    message = re.sub(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b",
        "[redacted-token]",
        message,
    )
    return " ".join(message.split())[:500]


# CONTROLS: Handles local user from profile for the current NoteVault workflow.
def _local_user_from_profile(profile, supabase_user_id, email):
    # CONTROLS: Stores the student display name for the local user from profile workflow.
    full_name = str(profile.get("full_name") or "").strip()
    # CONTROLS: Stores the selected academic branch code for the local user from profile workflow.
    branch_code = str(profile.get("branch") or "").strip().upper()
    if branch_code == "CV":
        # CONTROLS: Stores the selected academic branch code for the local user from profile workflow.
        branch_code = "CE"
    # CONTROLS: Stores the semester value for the local user from profile workflow.
    semester = parse_semester_number(profile.get("semester"))
    teacher_status = str(profile.get("teacher_status") or "").strip().lower()
    profile_role = str(profile.get("role") or "").strip().lower()
    if profile_role == "admin":
        role = "admin"
    elif profile_role == "teacher" and teacher_status == "approved":
        role = "teacher"
    else:
        role = "student"
    pending_teacher = teacher_status in {"pending", "rejected"}
    if not semester and (
        role in {"teacher", "admin"} or pending_teacher
    ):
        semester = 1
    # CONTROLS: Stores the academic year value for the local user from profile workflow.
    academic_year = academic_year_for_semester(semester) if semester else None
    branch_is_valid = bool(db.session.get(Branch, branch_code)) if branch_code else False
    if (
        not full_name
        or len(full_name) > 100
        or (
            role == "student"
            and not pending_teacher
            and not branch_is_valid
        )
        or (branch_code and not branch_is_valid)
        or (role == "student" and not semester)
        or academic_year not in ACADEMIC_YEAR_OPTIONS
    ):
        raise ValueError("The saved profile is missing valid onboarding information.")

    # CONTROLS: Stores the user value for the local user from profile workflow.
    user = User.query.filter_by(auth_user_id=supabase_user_id).first()
    if not user:
        # CONTROLS: Stores the user value for the local user from profile workflow.
        user = User.query.filter_by(email=email).first()
    if not user:
        # CONTROLS: Stores the user value for the local user from profile workflow.
        user = User(
            full_name=full_name,
            email=email,
            password_hash=generate_password_hash(secrets.token_urlsafe(32)),
            role=role,
        )
        db.session.add(user)

    # CONTROLS: Stores the Supabase account identifier for the local user from profile workflow.
    user.auth_user_id = supabase_user_id
    # CONTROLS: Stores the account email address for the local user from profile workflow.
    user.email = email
    # CONTROLS: Stores the student display name for the local user from profile workflow.
    user.full_name = full_name
    # CONTROLS: Stores the selected academic branch code for the local user from profile workflow.
    user.branch_code = branch_code or None
    # CONTROLS: Stores the semester value for the local user from profile workflow.
    user.semester = semester
    # CONTROLS: Stores the academic year value for the local user from profile workflow.
    user.academic_year = academic_year
    user.role = role
    user.designation = str(profile.get("designation") or "").strip()[:100] or None
    user.gender = normalize_gender(
        profile.get("gender")
        if profile.get("gender") is not None
        else getattr(user, "gender", None)
    )
    user.teacher_status = teacher_status or "not_requested"
    user.is_verified = bool(profile.get("is_verified"))
    user.verified_by = profile.get("verified_by")
    user.section = str(profile.get("section") or "").strip()
    db.session.commit()
    return user


# CONTROLS: Saves the signed-in user details in the browser session.
def set_authenticated_session(
    user,
    email,
    supabase_user_id=None,
):
    session.clear()
    # CONTROLS: Stores the authenticated id value for the set authenticated session workflow.
    authenticated_id = supabase_user_id or user.auth_user_id
    # CONTROLS: Stores the student account identifier for the set authenticated session workflow.
    session["user_id"] = str(authenticated_id) if authenticated_id else user.id
    # CONTROLS: Stores the account email address for the set authenticated session workflow.
    session["email"] = str(email).strip().lower()[:120]
    # CONTROLS: Stores the student display name for the set authenticated session workflow.
    session["full_name"] = str(user.full_name or "").strip()[:100]
    # CONTROLS: Stores the selected academic branch code for the set authenticated session workflow.
    branch_code = normalize_community_branch(user.branch_code)
    # CONTROLS: Stores the branch value for the set authenticated session workflow.
    session["branch"] = branch_code
    # CONTROLS: Stores the local user id value for the set authenticated session workflow.
    session["local_user_id"] = int(user.id)
    session["gender"] = normalize_gender(getattr(user, "gender", None))
    if user.role and user.role != "student":
        # CONTROLS: Stores the role value for the set authenticated session workflow.
        session["role"] = user.role
    # CONTROLS: Stores the semester value for the set authenticated session workflow.
    session["semester"] = user.semester
    if user.academic_year:
        # CONTROLS: Stores the academic year value for the set authenticated session workflow.
        session["academic_year"] = user.academic_year
    if getattr(user, "designation", None):
        session["designation"] = user.designation
    # CONTROLS: Stores the permanent value for the set authenticated session workflow.
    session.permanent = True


# CONTROLS: Saves the Supabase account and profile details in the browser session.
def set_auth_session(
    response,
    user_id,
    email,
    full_name,
    branch=None,
    semester=None,
    section=None,
    onboarding_complete=False,
    local_user_id=None,
    role="student",
    academic_year=None,
    designation=None,
    preserve_device_session=False,
    gender=None,
    teacher_status=None,
):
    existing_device_token = session.get("device_session_token")
    existing_device_info = session.get("active_device_info")
    existing_last_login = session.get("last_login_at")
    if preserve_device_session and existing_device_token:
        device_session_token = existing_device_token
        device_info = existing_device_info or current_device_label()
        last_login_at = existing_last_login or datetime.now(timezone.utc).isoformat()
    else:
        device_session_token = secrets.token_urlsafe(32)
        device_info = current_device_label()
        last_login_at = datetime.now(timezone.utc).isoformat()
        persist_device_session(
            user_id,
            device_session_token,
            device_info,
            last_login_at,
        )

    session.clear()
    # CONTROLS: Stores the permanent value for the set auth session workflow.
    session.permanent = True
    # CONTROLS: Stores the student account identifier for the set auth session workflow.
    session["user_id"] = str(user_id)
    # CONTROLS: Stores the account email address for the set auth session workflow.
    session["email"] = str(email or "").strip().lower()[:120]
    # CONTROLS: Stores the student display name for the set auth session workflow.
    session["full_name"] = str(full_name or "").strip()[:100]
    # CONTROLS: Stores the branch value for the set auth session workflow.
    session["branch"] = branch
    session["gender"] = normalize_gender(gender or session.get("gender"))
    session["device_session_token"] = device_session_token
    session["active_device_info"] = device_info
    session["last_login_at"] = last_login_at
    session["role"] = role or "student"
    if teacher_status:
        session["teacher_status"] = str(teacher_status)
    if semester is not None:
        # CONTROLS: Stores the semester value for the set auth session workflow.
        session["semester"] = semester
    if section is not None:
        # CONTROLS: Stores the section value for the set auth session workflow.
        session["section"] = section
    if local_user_id is not None:
        # CONTROLS: Stores the local user id value for the set auth session workflow.
        session["local_user_id"] = int(local_user_id)
    if academic_year is not None:
        # CONTROLS: Stores the academic year value for the set auth session workflow.
        session["academic_year"] = academic_year
    if designation:
        session["designation"] = str(designation).strip()[:100]
    if onboarding_complete:
        # CONTROLS: Stores the onboarding complete value for the set auth session workflow.
        session["onboarding_complete"] = True
    # CONTROLS: Stores the payload value for the set auth session workflow.
    payload = {
        "uid": str(user_id),
        "email": session["email"],
        "name": session["full_name"],
        "branch": branch,
        "device_session_token": device_session_token,
        "active_device_info": device_info,
        "last_login_at": last_login_at,
    }
    if semester is not None:
        # CONTROLS: Stores the semester value for the set auth session workflow.
        payload["semester"] = semester
    if section is not None:
        # CONTROLS: Stores the section value for the set auth session workflow.
        payload["section"] = section
    if local_user_id is not None:
        # CONTROLS: Stores the lid value for the set auth session workflow.
        payload["lid"] = int(local_user_id)
    payload["r"] = session["role"]
    if teacher_status:
        payload["teacher_status"] = str(teacher_status)
    if academic_year is not None:
        # CONTROLS: Stores the ay value for the set auth session workflow.
        payload["ay"] = academic_year
    if designation:
        payload["designation"] = str(designation).strip()[:100]
    payload["gender"] = session["gender"]
    if onboarding_complete:
        # CONTROLS: Stores the onboarding complete value for the set auth session workflow.
        payload["onboarding_complete"] = True
    response.set_cookie(
        "nv_auth",
        URLSafeTimedSerializer(SECRET_KEY).dumps(payload),
        max_age=604800,
        httponly=True,
        secure=bool(os.environ.get("VERCEL")),
        samesite="Lax",
        path="/",
    )
    return response


# CONTROLS: Checks whether the student profile has the required academic details.
def profile_has_completed_onboarding(profile):
    if not profile:
        return False
    profile_role = str(profile.get("role") or "student").strip().lower()
    teacher_status = str(profile.get("teacher_status") or "").strip().lower()
    if profile_role == "admin" or (
        profile_role == "teacher" and teacher_status == "approved"
    ):
        return bool(str(profile.get("full_name") or "").strip())
    if teacher_status in {"pending", "rejected"}:
        return bool(
            profile.get("onboarding_completed")
            and str(profile.get("full_name") or "").strip()
            and parse_semester_number(profile.get("semester"))
        )
    return bool(
        str(profile.get("branch") or "").strip()
        and parse_semester_number(profile.get("semester"))
    )


# CONTROLS: Saves completed profile details and sends the student to the correct page.
def completed_profile_redirect(user_id, email, profile, fallback_full_name=""):
    # CONTROLS: Stores the profile value for the completed profile redirect workflow.
    profile = dict(profile)
    # CONTROLS: Stores the student display name for the completed profile redirect workflow.
    profile["full_name"] = (
        str(profile.get("full_name") or "").strip()
        or str(fallback_full_name or "").strip()
        or str(email).split("@", 1)[0]
    )
    # CONTROLS: Stores the user value for the completed profile redirect workflow.
    user = _local_user_from_profile(profile, str(user_id), email)
    # CONTROLS: Stores the semester value for the completed profile redirect workflow.
    semester = parse_semester_number(profile.get("semester"))
    # CONTROLS: Stores the section value for the completed profile redirect workflow.
    section = str(profile.get("section") or "").strip()
    return set_auth_session(
        redirect(url_for("dashboard")),
        user_id,
        email,
        user.full_name,
        normalize_community_branch(user.branch_code) or None,
        semester=semester,
        section=section,
        onboarding_complete=True,
        local_user_id=user.id,
        role=user.role,
        academic_year=user.academic_year,
        designation=getattr(user, "designation", None),
        gender=getattr(user, "gender", None),
        teacher_status=getattr(user, "teacher_status", None),
    )


# CONTROLS: Handles auth identity from cookie for the current NoteVault workflow.
def auth_identity_from_cookie():
    # CONTROLS: Stores the cookie value value for the auth identity from cookie workflow.
    cookie_value = request.cookies.get("nv_auth")
    if not cookie_value:
        return None
    try:
        # CONTROLS: Stores the payload value for the auth identity from cookie workflow.
        payload = URLSafeTimedSerializer(SECRET_KEY).loads(
            cookie_value,
            max_age=604800,
        )
    except BadSignature:
        return None
    if not isinstance(payload, dict):
        return None
    # CONTROLS: Stores the student account identifier for the auth identity from cookie workflow.
    user_id = payload.get("uid")
    # CONTROLS: Stores the account email address for the auth identity from cookie workflow.
    email = payload.get("email")
    # CONTROLS: Stores the student display name for the auth identity from cookie workflow.
    full_name = payload.get("name")
    # CONTROLS: Stores the branch value for the auth identity from cookie workflow.
    branch = payload.get("branch")
    # CONTROLS: Stores the semester value for the auth identity from cookie workflow.
    semester = payload.get("semester")
    # CONTROLS: Stores the section value for the auth identity from cookie workflow.
    section = payload.get("section")
    # CONTROLS: Stores the onboarding complete value for the auth identity from cookie workflow.
    onboarding_complete = payload.get("onboarding_complete")
    # CONTROLS: Stores the local user id value for the auth identity from cookie workflow.
    local_user_id = payload.get("lid")
    # CONTROLS: Stores the role value for the auth identity from cookie workflow.
    role = payload.get("r", "student")
    designation = payload.get("designation")
    gender = payload.get("gender", "boy")
    teacher_status = payload.get("teacher_status", "")
    requested_role = payload.get("requested_role", "student")
    # CONTROLS: Stores the academic year value for the auth identity from cookie workflow.
    academic_year = payload.get("ay")
    device_session_token = payload.get("device_session_token")
    device_info = payload.get("active_device_info")
    last_login_at = payload.get("last_login_at")
    if (
        not isinstance(user_id, str)
        or not user_id
        or len(user_id) > 128
        or not isinstance(email, str)
        or not email
        or len(email) > 120
        or not isinstance(full_name, str)
        or len(full_name) > 100
        or (branch is not None and (not isinstance(branch, str) or len(branch) > 10))
        or (
            semester is not None
            and not (
                not isinstance(semester, bool)
                and (
                    isinstance(semester, int)
                    or isinstance(semester, str) and len(semester) <= 16
                )
            )
        )
        or (section is not None and (not isinstance(section, str) or len(section) > 40))
        or (
            onboarding_complete is not None
            and not isinstance(onboarding_complete, bool)
        )
        or (
            local_user_id is not None
            and (
                not isinstance(local_user_id, int)
                or isinstance(local_user_id, bool)
                or local_user_id < 1
            )
        )
        or not isinstance(role, str)
        or role not in {"student", "teacher", "admin"}
        or (
            designation is not None
            and (not isinstance(designation, str) or len(designation) > 100)
        )
        or not isinstance(gender, str)
        or gender not in {"boy", "girl"}
        or teacher_status not in {"", "not_requested", "pending", "approved", "rejected"}
        or requested_role not in {"student", "teacher"}
        or (
            academic_year is not None
            and (not isinstance(academic_year, str) or len(academic_year) > 20)
        )
        or (
            device_session_token is not None
            and (
                not isinstance(device_session_token, str)
                or not device_session_token
                or len(device_session_token) > 128
            )
        )
        or (
            device_info is not None
            and (not isinstance(device_info, str) or len(device_info) > 100)
        )
        or (
            last_login_at is not None
            and (not isinstance(last_login_at, str) or len(last_login_at) > 64)
        )
    ):
        return None
    # CONTROLS: Stores the signed-in identity details for the auth identity from cookie workflow.
    identity = {
        "user_id": user_id,
        "email": email,
        "full_name": full_name,
        "branch": branch,
        "gender": gender,
    }
    if semester is not None:
        # CONTROLS: Stores the semester value for the auth identity from cookie workflow.
        identity["semester"] = semester
    if section is not None:
        # CONTROLS: Stores the section value for the auth identity from cookie workflow.
        identity["section"] = section
    if onboarding_complete is not None:
        # CONTROLS: Stores the onboarding complete value for the auth identity from cookie workflow.
        identity["onboarding_complete"] = onboarding_complete
    if local_user_id is not None:
        # CONTROLS: Stores the local user id value for the auth identity from cookie workflow.
        identity["local_user_id"] = local_user_id
    if "r" in payload:
        # CONTROLS: Stores the role value for the auth identity from cookie workflow.
        identity["role"] = role
    if teacher_status:
        identity["teacher_status"] = teacher_status
    if requested_role == "teacher":
        identity["requested_role"] = requested_role
    if designation is not None:
        identity["designation"] = designation
    if academic_year is not None:
        # CONTROLS: Stores the academic year value for the auth identity from cookie workflow.
        identity["academic_year"] = academic_year
    if device_session_token is not None:
        identity["device_session_token"] = device_session_token
    if device_info is not None:
        identity["active_device_info"] = device_info
    if last_login_at is not None:
        identity["last_login_at"] = last_login_at
    return identity



# CONTROLS: Restores a signed-in session from its secure browser cookie.
def restore_auth_session_from_cookie():
    if session.get("user_id"):
        return False
    # CONTROLS: Stores the signed-in identity details for the restore auth session from cookie workflow.
    identity = auth_identity_from_cookie()
    if not identity:
        return False
    session.clear()
    # CONTROLS: Stores the permanent value for the restore auth session from cookie workflow.
    session.permanent = True
    # CONTROLS: Stores the student account identifier for the restore auth session from cookie workflow.
    session["user_id"] = identity["user_id"]
    # CONTROLS: Stores the account email address for the restore auth session from cookie workflow.
    session["email"] = identity["email"]
    # CONTROLS: Stores the student display name for the restore auth session from cookie workflow.
    session["full_name"] = identity["full_name"]
    # CONTROLS: Stores the branch value for the restore auth session from cookie workflow.
    session["branch"] = identity["branch"]
    for key in (
        "semester",
        "section",
        "onboarding_complete",
        "local_user_id",
        "role",
        "teacher_status",
        "requested_role",
        "designation",
        "gender",
        "academic_year",
        "device_session_token",
        "active_device_info",
        "last_login_at",
    ):
        if key in identity:
            # CONTROLS: Stores the stored value value for the restore auth session from cookie workflow.
            session[key] = identity[key]
    return True


# CONTROLS: Stores the temporary session used while academic setup is unfinished.
def set_pending_onboarding_session(
    supabase_user_id,
    email,
    auth_session,
    full_name=None,
    role="student",
    profile_metadata=None,
):
    store_auth_session(supabase_user_id, auth_session)
    session.clear()
    # CONTROLS: Stores the student account identifier for the set pending onboarding session workflow.
    session["user_id"] = str(supabase_user_id)
    # CONTROLS: Stores the account email address for the set pending onboarding session workflow.
    session["email"] = email
    # CONTROLS: Stores the student display name for the set pending onboarding session workflow.
    session["full_name"] = (full_name or "").strip()[:100]
    requested_role = str(
        (profile_metadata or {}).get("requested_role")
        or (
            "teacher"
            if (profile_metadata or {}).get("teacher_status") == "pending"
            else role
        )
    ).strip().lower()
    if requested_role == "teacher":
        session["requested_role"] = "teacher"
    teacher_status = str(
        (profile_metadata or {}).get("teacher_status") or ""
    ).strip().lower()
    if teacher_status in {"pending", "approved", "rejected"}:
        session["teacher_status"] = teacher_status
    if role == "teacher" and teacher_status == "approved":
        session["role"] = "teacher"
        designation = str((profile_metadata or {}).get("designation") or "").strip()
        if designation:
            session["designation"] = designation[:100]
    session["gender"] = normalize_gender((profile_metadata or {}).get("gender"))
    for field in ("branch", "semester", "section"):
        value = (profile_metadata or {}).get(field)
        if value not in (None, ""):
            session[field] = str(value)[:100]
    # CONTROLS: Stores the permanent value for the set pending onboarding session workflow.
    session.permanent = True


# CONTROLS: Returns the pending Supabase authentication session identifier.
def pending_auth_session_id(supabase_user_id):
    # CONTROLS: Stores the auth session value for the pending auth session id workflow.
    auth_session = (
        SupabaseAuthSession.query
        .filter_by(supabase_user_id=str(supabase_user_id))
        .order_by(SupabaseAuthSession.created_at.desc())
        .first()
    )
    return auth_session.session_id if auth_session else None


# CONTROLS: Creates a short-lived token for continuing profile setup.
def onboarding_session_token(supabase_user_id, email, auth_session_id):
    if not supabase_user_id or not email:
        return ""
    return URLSafeTimedSerializer(
        app.config["SECRET_KEY"],
        salt="notevault-onboarding",
    ).dumps({
        "user_id": str(supabase_user_id),
        "email": str(email).strip().lower(),
        "auth_session_id": auth_session_id,
        "role": session.get("role", "student"),
        "requested_role": session.get("requested_role", "student"),
        "teacher_status": session.get("teacher_status", ""),
        "designation": session.get("designation", ""),
        "gender": session.get("gender", "boy"),
    })



# CONTROLS: Restores the pending account and profile setup details.
def restore_onboarding_session(token, fallback_user_id, fallback_email):
    if not token:
        return None
    try:
        # CONTROLS: Stores the payload value for the restore onboarding session workflow.
        payload = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt="notevault-onboarding",
        ).loads(token, max_age=int(app.permanent_session_lifetime.total_seconds()))
    except BadSignature:
        return None

    if not isinstance(payload, dict):
        return None
    # CONTROLS: Stores the required values value for the restore onboarding session workflow.
    required_values = (
        payload.get("user_id"),
        payload.get("email"),
    )
    if not all(isinstance(value, str) and value for value in required_values):
        return None
    # CONTROLS: Stores the auth session id value for the restore onboarding session workflow.
    auth_session_id = payload.get("auth_session_id")
    if auth_session_id is not None and not isinstance(auth_session_id, str):
        return None
    role = payload.get("role", "student")
    requested_role = payload.get("requested_role", "student")
    teacher_status = payload.get("teacher_status", "")
    designation = payload.get("designation", "")
    gender = payload.get("gender", "boy")
    if (
        role not in {"student", "teacher"}
        or requested_role not in {"student", "teacher"}
        or teacher_status not in {"", "not_requested", "pending", "approved", "rejected"}
        or not isinstance(designation, str)
        or len(designation) > 100
        or not isinstance(gender, str)
        or gender not in {"boy", "girl"}
    ):
        return None
    if (
        str(fallback_user_id or "") != required_values[0]
        or str(fallback_email or "").strip().lower() != required_values[1]
    ):
        return None
    return {
        "user_id": required_values[0],
        "email": required_values[1],
        "auth_session_id": auth_session_id,
        "role": role,
        "requested_role": requested_role,
        "teacher_status": teacher_status,
        "designation": designation,
        "gender": gender,
    }


# CONTROLS: Stores signed identity details in secure browser cookies.
def set_signed_identity_cookies(
    response,
    user_id,
    email,
    full_name,
    role=None,
    designation=None,
    gender=None,
    requested_role=None,
    teacher_status=None,
):
    profile_role = str(role or session.get("role") or "student").strip().lower()
    if profile_role not in {"student", "teacher"}:
        profile_role = "student"
    profile_designation = str(
        designation or session.get("designation") or ""
    ).strip()[:100]
    profile_gender = normalize_gender(gender or session.get("gender"))
    # CONTROLS: Stores the signed-in identity details for the set signed identity cookies workflow.
    identity = {
        "nv_uid": str(user_id),
        "nv_email": str(email).strip().lower(),
        "nv_name": str(full_name or "").strip()[:100],
        "nv_profile": {
            "role": profile_role,
            "requested_role": (
                "teacher" if requested_role == "teacher" else "student"
            ),
            "teacher_status": (
                teacher_status
                if teacher_status in {"not_requested", "pending", "approved", "rejected"}
                else ""
            ),
            "designation": profile_designation,
            "gender": profile_gender,
        },
    }
    for cookie_name, value in identity.items():
        # CONTROLS: Stores the signed session-cookie serializer for the set signed identity cookies workflow.
        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt=f"notevault-{cookie_name}",
        )
        response.set_cookie(
            cookie_name,
            serializer.dumps(value),
            max_age=int(app.permanent_session_lifetime.total_seconds()),
            httponly=True,
            secure=app.config["SESSION_COOKIE_SECURE"],
            samesite="Lax",
            path="/",
        )
    return response


# CONTROLS: Stores the temporary OAuth verifier needed to finish sign-in.
def set_pkce_verifier_cookie(response, code_verifier):
    response.set_cookie(
        "nv_pkce",
        code_verifier,
        max_age=600,
        httponly=True,
        secure=bool(os.environ.get("VERCEL")),
        samesite="Lax",
        path="/",
    )
    return response


# CONTROLS: Removes the temporary OAuth verifier cookie.
def clear_pkce_verifier_cookie(response):
    response.delete_cookie(
        "nv_pkce",
        path="/",
        secure=bool(os.environ.get("VERCEL")),
        httponly=True,
        samesite="Lax",
    )
    return response


# CONTROLS: Reads and verifies signed identity details from browser cookies.
def signed_identity_from_cookies():
    # CONTROLS: Stores the signed-in identity details for the signed identity from cookies workflow.
    identity = {}
    for cookie_name, field_name in (
        ("nv_uid", "user_id"),
        ("nv_email", "email"),
        ("nv_name", "full_name"),
    ):
        # CONTROLS: Stores the cookie value value for the signed identity from cookies workflow.
        cookie_value = request.cookies.get(cookie_name)
        if not cookie_value:
            return None
        # CONTROLS: Stores the signed session-cookie serializer for the signed identity from cookies workflow.
        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt=f"notevault-{cookie_name}",
        )
        try:
            # CONTROLS: Stores the stored value value for the signed identity from cookies workflow.
            identity[field_name] = serializer.loads(
                cookie_value,
                max_age=int(app.permanent_session_lifetime.total_seconds()),
            )
        except BadSignature:
            return None

    profile_cookie = request.cookies.get("nv_profile")
    if profile_cookie:
        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt="notevault-nv_profile",
        )
        try:
            profile_identity = serializer.loads(
                profile_cookie,
                max_age=int(app.permanent_session_lifetime.total_seconds()),
            )
        except BadSignature:
            return None
        if not isinstance(profile_identity, dict):
            return None
        role = profile_identity.get("role", "student")
        requested_role = profile_identity.get("requested_role", "student")
        teacher_status = profile_identity.get("teacher_status", "")
        designation = profile_identity.get("designation", "")
        gender = profile_identity.get("gender", "boy")
        if (
            role not in {"student", "teacher"}
            or requested_role not in {"student", "teacher"}
            or teacher_status not in {"", "not_requested", "pending", "approved", "rejected"}
            or not isinstance(designation, str)
            or len(designation) > 100
            or not isinstance(gender, str)
            or gender not in {"boy", "girl"}
        ):
            return None
        identity["role"] = role
        identity["requested_role"] = requested_role
        identity["teacher_status"] = teacher_status
        identity["designation"] = designation
        identity["gender"] = gender
    else:
        identity["role"] = "student"
        identity["designation"] = ""
        identity["gender"] = "boy"

    # CONTROLS: Stores the student account identifier for the signed identity from cookies workflow.
    user_id = identity["user_id"]
    # CONTROLS: Stores the account email address for the signed identity from cookies workflow.
    email = identity["email"]
    # CONTROLS: Stores the student display name for the signed identity from cookies workflow.
    full_name = identity["full_name"]
    if (
        not isinstance(user_id, str)
        or not user_id
        or len(user_id) > 128
        or not isinstance(email, str)
        or not email
        or len(email) > 120
        or not isinstance(full_name, str)
        or len(full_name) > 100
    ):
        return None
    return identity



# CONTROLS: Restores the user identity needed to continue onboarding.
def restore_pending_identity(
    user_id,
    email,
    full_name="",
    role="student",
    designation="",
    gender="boy",
    requested_role="student",
    teacher_status="",
):
    session.clear()
    # CONTROLS: Stores the student account identifier for the restore pending identity workflow.
    session["user_id"] = str(user_id)
    # CONTROLS: Stores the account email address for the restore pending identity workflow.
    session["email"] = str(email).strip().lower()
    # CONTROLS: Stores the student display name for the restore pending identity workflow.
    session["full_name"] = str(full_name or "")[:100]
    session["gender"] = normalize_gender(gender)
    if requested_role == "teacher":
        session["requested_role"] = "teacher"
    if teacher_status in {"pending", "approved", "rejected"}:
        session["teacher_status"] = teacher_status
    if role == "teacher" and teacher_status == "approved":
        session["role"] = "teacher"
        if designation:
            session["designation"] = str(designation)[:100]
    # CONTROLS: Stores the permanent value for the restore pending identity workflow.
    session.permanent = True


# CONTROLS: Removes the signed identity cookies from the browser.
def clear_signed_identity_cookies(response):
    for cookie_name in ("nv_uid", "nv_email", "nv_name", "nv_profile"):
        response.delete_cookie(
            cookie_name,
            path="/",
            secure=app.config["SESSION_COOKIE_SECURE"],
            httponly=True,
            samesite="Lax",
        )
    return response


# CONTROLS: Removes the authentication cookie from the browser.
def clear_auth_cookie(response):
    response.delete_cookie(
        "nv_auth",
        path="/",
        secure=bool(os.environ.get("VERCEL")),
        httponly=True,
        samesite="Lax",
    )
    return response


# CONTROLS: Completes Supabase sign-in and stores the resulting user session.
def complete_supabase_auth(auth_user, auth_session, expected_role=None):
    # CONTROLS: Stores the student account identifier for the complete supabase auth workflow.
    user_id = auth_response_value(auth_user, "id")
    # CONTROLS: Stores the account email address for the complete supabase auth workflow.
    email = str(auth_response_value(auth_user, "email") or "").strip().lower()
    if not user_id or not email or len(email) > 120:
        raise ValueError("Supabase did not return a valid user identity.")

    # CONTROLS: Stores the user metadata value for the complete supabase auth workflow.
    user_metadata = auth_response_value(auth_user, "user_metadata") or {}
    # CONTROLS: Stores the profile value for the complete supabase auth workflow.
    profile = get_user_profile(user_id, email)
    profile_role = str((profile or {}).get("role") or "").strip().lower()
    teacher_status = str(
        (profile or {}).get("teacher_status") or ""
    ).strip().lower()
    saved_role = (
        "admin"
        if profile_role == "admin"
        else "teacher"
        if profile_role == "teacher" and teacher_status == "approved"
        else "student"
    )
    requested_role = (
        "teacher"
        if (profile or {}).get("teacher_status") in {"pending", "rejected"}
        or user_metadata.get("requested_role") == "teacher"
        else "student"
    )
    saved_gender = normalize_gender(
        (profile or {}).get("gender") or user_metadata.get("gender")
    )
    if profile:
        profile = dict(profile)
        profile["role"] = saved_role
        profile["teacher_status"] = teacher_status
        profile.setdefault("gender", saved_gender)
        if user_metadata.get("designation"):
            profile.setdefault("designation", user_metadata["designation"])
    pending_teacher_login = (
        expected_role == "teacher"
        and requested_role == "teacher"
        and saved_role == "student"
    )
    if (
        expected_role
        and saved_role != expected_role
        and saved_role != "admin"
        and not pending_teacher_login
    ):
        flash(
            "This account is registered as a "
            f"{saved_role.title()}. Select the {saved_role.title()} tab to sign in.",
            "error",
        )
        return render_template(
            "login.html",
            auth_view="signin",
            selected_role=expected_role,
        )
    if pending_teacher_login:
        flash(
            "Your Teacher request is pending admin approval. You are signed in "
            "with student access until it is approved.",
            "info",
        )
    if profile_has_completed_onboarding(profile):
        # CONTROLS: Stores the student display name for the complete supabase auth workflow.
        full_name = (
            profile.get("full_name")
            or user_metadata.get("full_name")
            or user_metadata.get("name")
            or str(email).split("@", 1)[0]
        )
        # CONTROLS: Stores the response value for the complete supabase auth workflow.
        response = completed_profile_redirect(
            user_id,
            email,
            profile,
            full_name,
        )
        response = set_signed_identity_cookies(
            response,
            user_id,
            email,
            full_name,
            gender=saved_gender,
        )
        log_user_activity(
            {
                "user_id": user_id,
                "email": email,
                "full_name": full_name,
                "role": saved_role,
            },
            "login",
            "Authenticated sign-in",
        )
        return response


    # CONTROLS: Stores the student display name for the complete supabase auth workflow.
    full_name = (
        user_metadata.get("full_name")
        or user_metadata.get("name")
        or auth_response_value(auth_user, "full_name")
        or ""
    )
    set_pending_onboarding_session(
        str(user_id),
        email,
        auth_session,
        full_name,
        saved_role,
        {
            **user_metadata,
            "requested_role": requested_role,
            "teacher_status": teacher_status
            or user_metadata.get("teacher_status", ""),
        },
    )
    response = set_signed_identity_cookies(
        redirect(url_for("onboarding")),
        user_id,
        email,
        full_name,
        gender=saved_gender,
        role=saved_role if saved_role in {"student", "teacher"} else "student",
        requested_role=requested_role,
        teacher_status=teacher_status
        or user_metadata.get("teacher_status", ""),
    )
    log_user_activity(
        {
            "user_id": user_id,
            "email": email,
            "full_name": full_name,
            "role": saved_role,
        },
        "login",
        "Authenticated sign-in; onboarding required",
    )
    return response


# CONTROLS: Checks that a new password meets the account-registration rules.
def validate_signup_password(password):
    # CONTROLS: Stores the errors value for the validate signup password workflow.
    errors = []
    if len(password) < 8:
        errors.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        errors.append("an uppercase letter")
    if not re.search(r"[0-9]", password):
        errors.append("a number")
    if not any(character in PASSWORD_SPECIAL_CHARACTERS for character in password):
        errors.append("a special symbol")
    return errors


# ==================================================
# 5. PUBLIC & AUTHENTICATION ROUTES
# ==================================================

# CONTROLS: Flask endpoint / for the home feature.
@app.route("/")
def home():
    """Landing page."""
    subject_catalog = curriculum_subject_catalog()
    # CONTROLS: Stores the cacheable value for the home workflow.
    cacheable = not has_authenticated_session() and not session.get("_flashes")
    # CONTROLS: Stores the response value for the home workflow.
    response = app.make_response(render_template(
        "index.html",
        branch_options=BRANCH_OPTIONS,
        semester_options=SEMESTER_OPTIONS,
        subject_catalog=subject_catalog,
        subject_choices=subject_choices_for(subject_catalog),
        note_type_options=NOTE_TYPE_OPTIONS,
    ))
    if cacheable:
        # CONTROLS: Stores the cache control value for the home workflow.
        response.headers["Cache-Control"] = (
            "public, s-maxage=120, stale-while-revalidate=600"
        )
    else:
        # CONTROLS: Stores the cache control value for the home workflow.
        response.headers["Cache-Control"] = "private, no-store"
    return response



# CONTROLS: Flask endpoint /manifest.json for the web manifest feature.
@app.route("/manifest.json")
def web_manifest():
    # CONTROLS: Stores the response value for the web manifest workflow.
    response = app.make_response(render_template("manifest.json"))
    # CONTROLS: Stores the mimetype value for the web manifest workflow.
    response.mimetype = "application/manifest+json"
    return response


# CONTROLS: Flask endpoint /login for the login feature.
@app.route("/login", methods=["GET", "POST"])
def login():
    """Sign in with a confirmed Supabase email/password account."""
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    if has_authenticated_session():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        # CONTROLS: Stores the retry after value for the login workflow.
        retry_after = consume_rate_limit("auth", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many sign-in attempts. Please wait and try again.", "error")
            return render_template("login.html", auth_view="signin"), 429, {
                "Retry-After": str(retry_after)
            }

        # CONTROLS: Stores the account email address for the login workflow.
        email = request.form.get("email", "").strip().lower()
        # CONTROLS: Stores the password value for the login workflow.
        password = request.form.get("password", "")
        requested_role = (
            "teacher" if request.form.get("role", "student") == "teacher"
            else "student"
        )
        if not email or not password:
            flash("Enter your email and password.", "error")
            return render_template("login.html", auth_view="signin")

        if app.config.get("AUTH_TEST_LOCAL_LOGIN"):
            # CONTROLS: Stores the local user value for the login workflow.
            local_user = User.query.filter_by(email=email).first()
            if local_user:
                if check_password_hash(local_user.password_hash, password):
                    if (local_user.role or "student") != requested_role:
                        flash(
                            f"This account is registered as a {(local_user.role or 'student').title()}. "
                            f"Select the {(local_user.role or 'student').title()} tab to sign in.",
                            "error",
                        )
                        return render_template(
                            "login.html",
                            auth_view="signin",
                            selected_role=requested_role,
                        )
                    # CONTROLS: Stores the response value for the login workflow.
                    response = set_auth_session(
                        redirect(url_for("dashboard")),
                        local_user.id,
                        local_user.email,
                        local_user.full_name,
                        local_user.branch_code,
                        semester=local_user.semester,
                        local_user_id=local_user.id,
                        role=local_user.role,
                        academic_year=local_user.academic_year,
                        designation=local_user.designation,
                        gender=local_user.gender,
                    )
                    log_user_activity(local_user, "login", "Local sign-in")
                    return response
                flash("Invalid email or password. Please try again.", "error")
                return render_template("login.html", auth_view="signin")

        try:
            # CONTROLS: Stores the auth response value for the login workflow.
            auth_response = sign_in_with_password(email, password)
        except Exception as error:
            app.logger.exception("Supabase email sign-in failed")
            flash(auth_error_message(error), "error")
            return render_template("login.html", auth_view="signin")

        # CONTROLS: Stores the auth user value for the login workflow.
        auth_user = auth_response_value(auth_response, "user")
        # CONTROLS: Stores the auth session value for the login workflow.
        auth_session = auth_response_value(auth_response, "session")
        if not auth_user or not auth_session:
            flash("Please verify your email address before signing in.", "error")
            return render_template("login.html", auth_view="signin")
        # CONTROLS: Stores the confirmed at value for the login workflow.
        confirmed_at = (
            auth_response_value(auth_user, "email_confirmed_at")
            or auth_response_value(auth_user, "confirmed_at")
        )
        if not confirmed_at:
            flash("Please verify your email address before signing in.", "error")
            return render_template("login.html", auth_view="signin")
        try:
            return complete_supabase_auth(
                auth_user,
                auth_session,
                expected_role=requested_role,
            )
        except Exception as error:
            db.session.rollback()
            app.logger.exception("Could not complete the Supabase sign-in")
            flash(auth_error_message(error), "error")
            return render_template("login.html", auth_view="signin"), 503

    return render_template(
        "login.html",
        auth_view=request.args.get("view", "signin"),
    )


# CONTROLS: Flask endpoint /signup for the signup feature.
@app.route("/signup", methods=["GET", "POST"])
def signup():
    """Create an email/password account through Supabase Auth."""
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    if has_authenticated_session():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        # CONTROLS: Stores the retry after value for the signup workflow.
        retry_after = consume_rate_limit("auth", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many sign-up attempts. Please wait and try again.", "error")
            return render_template("login.html", auth_view="signup"), 429, {
                "Retry-After": str(retry_after)
            }

        # CONTROLS: Stores the account email address for the signup workflow.
        email = request.form.get("email", "").strip().lower()
        # CONTROLS: Stores the password value for the signup workflow.
        password = request.form.get("password", "")
        # CONTROLS: Stores the confirm password value for the signup workflow.
        confirm_password = request.form.get("confirm_password", "")
        requested_role = (
            "teacher" if request.form.get("role", "student") == "teacher"
            else "student"
        )
        profile_metadata = {
            "full_name": request.form.get("full_name", "").strip()[:100],
            "branch": request.form.get("branch", "").strip().upper()[:10],
            "semester": request.form.get("semester", "").strip()[:10],
            "designation": request.form.get("designation", "").strip()[:100],
            "gender": normalize_gender(request.form.get("gender")),
        }

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 120:
            flash("Enter a valid email address.", "error")
            return render_template("login.html", auth_view="signup")
        # CONTROLS: Stores the password errors value for the signup workflow.
        password_errors = validate_signup_password(password)
        if password_errors:
            flash(
                "Password must include " + ", ".join(password_errors) + ".",
                "error",
            )
            return render_template("login.html", auth_view="signup")
        if password != confirm_password:
            flash("The password fields do not match.", "error")
            return render_template("login.html", auth_view="signup")

        # CONTROLS: Stores the callback url value for the signup workflow.
        callback_url = url_for("auth_callback", _external=True)
        try:
            sign_up_with_password(
                email,
                password,
                callback_url,
                requested_role,
                profile_metadata,
            )
        except Exception as error:
            if "already registered" in str(error).casefold():
                flash("An account with that email already exists. Please sign in.", "error")
            else:
                app.logger.exception("Supabase email sign-up failed")
                flash("Could not create your account. Please try again.", "error")
            return render_template("login.html", auth_view="signup")

        flash(
            "Account created. Check your email inbox and confirm your email address "
            "before signing in.",
            "success",
        )
        return redirect(url_for("login"))

    return render_template("login.html", auth_view="signup")


# CONTROLS: Flask endpoint /register for the register feature.
@app.route("/register", methods=["GET", "POST"])
def register():
    """Keep the former registration URL while exposing role-aware registration."""
    if request.method == "POST":
        return signup()
    if has_authenticated_session():
        return redirect(url_for("dashboard"))
    return render_template(
        "register.html",
        branches=BRANCHES_DATA,
    )


# CONTROLS: Flask endpoint /auth/google for the auth google feature.
@app.route("/auth/google")
def auth_google():
    if has_authenticated_session():
        return redirect(url_for("dashboard"))
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    try:
        # CONTROLS: Stores the callback url value for the auth google workflow.
        callback_url = url_for("auth_callback", _external=True)
        # CONTROLS: Stores the google oauth pending value for the auth google workflow.
        session["google_oauth_pending"] = True
        # CONTROLS: Stores the permanent value for the auth google workflow.
        session.permanent = True
        # CONTROLS: Stores the response value for the auth google workflow.
        response = start_google_oauth(
            callback_url,
            query_params={"prompt": "select_account"},
        )
        if not session.get("pkce_code_verifier"):
            raise RuntimeError("Supabase did not create an OAuth code verifier.")
        # CONTROLS: Stores the oauth url value for the auth google workflow.
        oauth_url = auth_response_value(response, "url")
        if not oauth_url:
            raise RuntimeError("Supabase did not return a Google OAuth URL.")
        # CONTROLS: Stores the code verifier value for the auth google workflow.
        code_verifier = session.pop("pkce_code_verifier")
        return set_pkce_verifier_cookie(
            redirect(oauth_url),
            code_verifier,
        )
    except Exception as error:
        session.pop("google_oauth_pending", None)
        session.pop("pkce_code_verifier", None)
        app.logger.exception("Could not start Google OAuth")
        flash(auth_error_message(error), "error")
        return clear_pkce_verifier_cookie(redirect(url_for("login")))


# CONTROLS: Flask endpoint /auth/callback for the auth callback feature.
@app.route("/auth/callback", methods=["GET", "POST"])
def auth_callback():
    # CONTROLS: Stores the permanent value for the auth callback workflow.
    session.permanent = True
    if request.method == "POST":
        if not session.get("google_oauth_pending"):
            flash("Google sign-in was not started in this browser session.", "error")
            return clear_pkce_verifier_cookie(redirect(url_for("login")))
        # CONTROLS: Stores the payload value for the auth callback workflow.
        payload = request.get_json(silent=True) or {}
        # CONTROLS: Stores the access token value for the auth callback workflow.
        access_token = payload.get("access_token")
        # CONTROLS: Stores the refresh token value for the auth callback workflow.
        refresh_token = payload.get("refresh_token")
        if not access_token or not refresh_token:
            flash("Google did not return a complete sign-in session.", "error")
            return clear_pkce_verifier_cookie(redirect(url_for("login")))
        try:
            # CONTROLS: Stores the auth response value for the auth callback workflow.
            auth_response = get_user_from_access_token(access_token)
            # CONTROLS: Stores the auth user value for the auth callback workflow.
            auth_user = auth_response_value(auth_response, "user")
            if not auth_user:
                raise ValueError("Supabase did not return a user for this sign-in.")
            # CONTROLS: Stores the expires at value for the auth callback workflow.
            expires_at = payload.get("expires_at")
            if not expires_at:
                # CONTROLS: Stores the expires in value for the auth callback workflow.
                expires_in = int(payload.get("expires_in") or 3600)
                # CONTROLS: Stores the expires at value for the auth callback workflow.
                expires_at = int(datetime.now(timezone.utc).timestamp()) + expires_in
            # CONTROLS: Stores the auth session value for the auth callback workflow.
            auth_session = {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": int(expires_at),
            }
            session.pop("google_oauth_pending", None)
            session.pop("pkce_code_verifier", None)
            return clear_pkce_verifier_cookie(
                complete_supabase_auth(auth_user, auth_session)
            )
        except Exception as error:
            db.session.rollback()
            app.logger.exception("Supabase fragment-token callback could not be completed")
            session.pop("google_oauth_pending", None)
            session.pop("pkce_code_verifier", None)
            flash(auth_error_message(error), "error")
            return clear_pkce_verifier_cookie(redirect(url_for("login")))

    if request.args.get("error"):
        session.pop("google_oauth_pending", None)
        session.pop("pkce_code_verifier", None)
        # CONTROLS: Stores the error message value for the auth callback workflow.
        error_message = (
            request.args.get("error_description")
            or request.args.get("error")
        )
        flash(auth_error_message(RuntimeError(error_message)), "error")
        return clear_pkce_verifier_cookie(redirect(url_for("login")))
    # CONTROLS: Stores the code value for the auth callback workflow.
    code = request.args.get("code", "").strip()
    # CONTROLS: Stores the token hash value for the auth callback workflow.
    token_hash = request.args.get("token_hash", "").strip()
    if not code and not token_hash:
        return render_template("auth_callback.html")
    try:
        if code:
            # CONTROLS: Stores the auth response value for the auth callback workflow.
            auth_response = exchange_oauth_code(
                code,
                code_verifier=(
                    request.cookies.get("nv_pkce")
                    or session.get("pkce_code_verifier")
                ),
            )
            session.pop("google_oauth_pending", None)
        else:
            # CONTROLS: Stores the token type value for the auth callback workflow.
            token_type = request.args.get("type", "email").strip().lower()
            if token_type not in {"email", "signup"}:
                flash("This confirmation link type is not supported.", "error")
                return clear_pkce_verifier_cookie(redirect(url_for("login")))
            # CONTROLS: Stores the auth response value for the auth callback workflow.
            auth_response = verify_email_token(token_hash, token_type)
        # CONTROLS: Stores the auth user value for the auth callback workflow.
        auth_user = auth_response_value(auth_response, "user")
        # CONTROLS: Stores the auth session value for the auth callback workflow.
        auth_session = auth_response_value(auth_response, "session")
        if not auth_user:
            raise ValueError("Supabase did not return a user for this sign-in.")
        if not auth_session:
            raise ValueError("Supabase did not return a session for this sign-in.")
        return clear_pkce_verifier_cookie(
            complete_supabase_auth(auth_user, auth_session)
        )
    except Exception as error:
        db.session.rollback()
        app.logger.exception("Supabase OAuth callback could not be completed")
        session.pop("google_oauth_pending", None)
        session.pop("pkce_code_verifier", None)
        flash(auth_error_message(error), "error")
        return clear_pkce_verifier_cookie(redirect(url_for("login")))


# CONTROLS: Flask endpoint /onboarding for the onboarding feature.
@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    # CONTROLS: Stores the form user id value for the onboarding workflow.
    form_user_id = request.form.get("user_id", "").strip() if request.method == "POST" else ""
    # CONTROLS: Stores the form email value for the onboarding workflow.
    form_email = request.form.get("email", "").strip().lower() if request.method == "POST" else ""
    # CONTROLS: Stores the continuation value for the onboarding workflow.
    continuation = None

    if request.method == "GET":
        if not session.get("user_id"):
            restore_auth_session_from_cookie()
        if not session.get("user_id"):
            # CONTROLS: Stores the signed-in identity details for the onboarding workflow.
            identity = signed_identity_from_cookies()
            if identity:
                restore_pending_identity(
                    identity["user_id"],
                    identity["email"],
                    identity["full_name"],
                    identity["role"],
                    identity["designation"],
                    identity["gender"],
                    identity.get("requested_role", "student"),
                    identity.get("teacher_status", ""),
                )

        onboarding_role = session.get(
            "requested_role",
            session.get("role", "student"),
        )
        # CONTROLS: Stores the profile user id value for the onboarding workflow.
        profile_user_id = session.get("user_id")
        # CONTROLS: Stores the profile email value for the onboarding workflow.
        profile_email = str(session.get("email") or "").strip().lower()
        if profile_user_id and profile_email:
            try:
                # CONTROLS: Stores the existing profile value for the onboarding workflow.
                existing_profile = get_user_profile(
                    profile_user_id,
                    profile_email,
                )
            except Exception:
                app.logger.exception(
                    "Could not look up the saved profile before onboarding"
                )
                return "Could not verify your saved profile with Supabase.", 503
            if profile_has_completed_onboarding(existing_profile):
                return completed_profile_redirect(
                    profile_user_id,
                    profile_email,
                    existing_profile,
                    session.get("full_name", ""),
                )
            saved_role = str((existing_profile or {}).get("role") or "").strip().lower()
            saved_status = str(
                (existing_profile or {}).get("teacher_status") or ""
            ).strip().lower()
            if saved_status in {"pending", "rejected"}:
                onboarding_role = "teacher"
            elif saved_role in {"student", "teacher"}:
                onboarding_role = (
                    "teacher"
                    if saved_role == "teacher" and saved_status == "approved"
                    else saved_role
                )

    if request.method == "POST":
        # CONTROLS: Stores the continuation value for the onboarding workflow.
        continuation = restore_onboarding_session(
            request.form.get("onboarding_session_token"),
            form_user_id,
            form_email,
        )

    if not has_pending_onboarding_session():
        if has_authenticated_session():
            return redirect(url_for("dashboard"))
        # CONTROLS: Stores the fallback identity value for the onboarding workflow.
        fallback_identity = (
            auth_identity_from_cookie()
            or signed_identity_from_cookies()
        )
        if fallback_identity:
            restore_pending_identity(
                fallback_identity["user_id"],
                fallback_identity["email"],
                fallback_identity["full_name"],
                fallback_identity["role"],
                fallback_identity["designation"],
                fallback_identity.get("gender", "boy"),
                fallback_identity.get("requested_role", "student"),
                fallback_identity.get("teacher_status", ""),
            )
        elif continuation:
            restore_pending_identity(
                continuation["user_id"],
                continuation["email"],
                role=continuation["role"],
                designation=continuation["designation"],
                gender=continuation["gender"],
                requested_role=continuation.get("requested_role", "student"),
                teacher_status=continuation.get("teacher_status", ""),
            )

    # CONTROLS: Stores the supabase user id value for the onboarding workflow.
    supabase_user_id = session.get("user_id")
    # CONTROLS: Stores the account email address for the onboarding workflow.
    email = str(session.get("email") or "").strip().lower()
    if not supabase_user_id or not email or not has_pending_onboarding_session():
        flash("Please sign in to complete your profile.", "error")
        return redirect(url_for("login"))

    if request.method == "POST" and (
        (form_user_id and form_user_id != str(supabase_user_id))
        or (form_email and form_email != email)
    ):
        flash("The submitted profile details do not match this sign-in.", "error")
        return redirect(url_for("login"))

    # CONTROLS: Stores the permanent value for the onboarding workflow.
    session.permanent = True
    # CONTROLS: Stores the auth session id value for the onboarding workflow.
    auth_session_id = (
        continuation.get("auth_session_id")
        if continuation
        else pending_auth_session_id(supabase_user_id)
    )
    if request.method == "GET":
        return render_template(
            "onboarding.html",
            branches=BRANCHES_DATA,
            semester_options=range(1, 9),
            section_options=SECTION_OPTIONS,
            full_name=session.get("full_name", ""),
            role=onboarding_role,
            user_id=supabase_user_id,
            email=email,
            onboarding_session_token=onboarding_session_token(
                supabase_user_id,
                email,
                auth_session_id,
            ),
        )

    try:
        # CONTROLS: Stores the existing profile value for the onboarding workflow.
        existing_profile = get_user_profile(
            supabase_user_id,
            email,
        )
        if profile_has_completed_onboarding(existing_profile):
            delete_auth_session(auth_session_id)
            return completed_profile_redirect(
                supabase_user_id,
                email,
                existing_profile,
                session.get("full_name", ""),
            )
    except Exception:
        app.logger.exception("Supabase user_profiles lookup failed during onboarding")
        return "Could not verify your saved profile with Supabase.", 503


    if request.method == "POST":
        # CONTROLS: Stores the student display name for the onboarding workflow.
        full_name = request.form.get("full_name", "").strip()
        # CONTROLS: Stores the branch value for the onboarding workflow.
        branch = request.form.get("branch", "").strip().upper()
        # CONTROLS: Stores the semester value for the onboarding workflow.
        semester = parse_semester_number(
            request.form.get("semester")
        )
        # CONTROLS: Stores the section value for the onboarding workflow.
        section = request.form.get("section", "").strip()
        submitted_role = request.form.get("role", session.get("role", "student"))
        role_is_valid = submitted_role in {"student", "teacher"}
        if not role_is_valid:
            flash("Choose Student or Teacher to continue.", "error")
            submitted_role = "student"
        role = submitted_role
        designation = request.form.get("designation", "").strip()[:100]
        existing_profile_role = str(
            (existing_profile or {}).get("role") or ""
        ).strip().lower()
        existing_teacher_approved = (
            existing_profile_role == "teacher"
            and str(
                (existing_profile or {}).get("teacher_status") or ""
            ).strip().lower() == "approved"
        )
        teacher_approved = (
            role == "teacher" and existing_teacher_approved
        )
        gender = normalize_gender(session.get("gender"))
        # CONTROLS: Stores the academic year value for the onboarding workflow.
        if role == "teacher" and not semester:
            semester = 1
        academic_year = academic_year_for_semester(semester) if semester else None
        # CONTROLS: Stores the valid branches value for the onboarding workflow.
        valid_branches = {branch_info["code"] for branch_info in BRANCHES_DATA}
        if (
            not role_is_valid
            or not full_name
            or len(full_name) > 100
            or (role == "student" and branch not in valid_branches)
            or (branch and branch not in valid_branches)
            or (role == "student" and not semester)
            or (role == "student" and section not in SECTION_OPTIONS)
        ):
            flash("Complete each field with a valid profile option.", "error")
            return render_template(
                "onboarding.html",
                branches=BRANCHES_DATA,
                semester_options=range(1, 9),
                section_options=SECTION_OPTIONS,
                full_name=full_name,
                role=role,
                user_id=supabase_user_id,
                email=email,
                onboarding_session_token=onboarding_session_token(
                    supabase_user_id,
                    email,
                    auth_session_id,
                ),
            ), 400


        # CONTROLS: Stores the profile value for the onboarding workflow.
        if not semester:
            semester = 1
            academic_year = academic_year_for_semester(semester)

        profile = {
            "user_id": supabase_user_id,
            "email": email,
            "full_name": full_name,
            "branch": branch,
            "semester": semester,
            "academic_year": academic_year,
            "section": section,
            "role": role,
            "teacher_status": (
                "approved" if teacher_approved else "pending"
            ) if role == "teacher" else "not_requested",
            "designation": designation or None,
            "gender": gender,
            "onboarding_completed": True,
        }
        try:
            save_user_profile(profile, teacher_approved=teacher_approved)
            try:
                update_auth_user_metadata(
                    supabase_user_id,
                    {
                        "role": "teacher" if teacher_approved else "student",
                        "requested_role": role,
                        "teacher_status": (
                            "approved" if teacher_approved else "pending"
                        ) if role == "teacher" else "not_requested",
                        "designation": designation or None,
                    },
                )
            except Exception:
                app.logger.exception(
                    "Could not synchronize onboarding role metadata"
                )
            # CONTROLS: Stores the user value for the onboarding workflow.
            user = _local_user_from_profile(profile, supabase_user_id, email)
            delete_auth_session(auth_session_id)
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save the user's onboarding profile")
            flash("Your profile could not be saved. Please try again.", "error")
            return render_template(
                "onboarding.html",
                branches=BRANCHES_DATA,
                semester_options=range(1, 9),
                section_options=SECTION_OPTIONS,
                full_name=full_name,
                role=role,
                user_id=supabase_user_id,
                email=email,
                onboarding_session_token=onboarding_session_token(
                    supabase_user_id,
                    email,
                    auth_session_id,
                ),
            ), 503


        # CONTROLS: Stores the response value for the onboarding workflow.
        response = set_auth_session(
            redirect(url_for("dashboard")),
            supabase_user_id,
            email,
            user.full_name,
            normalize_community_branch(user.branch_code) or None,
            semester=semester,
            section=section,
            onboarding_complete=True,
            local_user_id=user.id,
            role=user.role,
            academic_year=user.academic_year,
            designation=getattr(user, "designation", None),
            gender=getattr(user, "gender", gender),
            teacher_status=(
                "approved" if teacher_approved else "pending"
            ) if role == "teacher" else "not_requested",
        )
        if role == "teacher" and not teacher_approved:
            flash(
                "Teacher account request submitted. Your account has student "
                "access until an administrator approves it.",
                "info",
            )
        else:
            flash(f"Welcome to NoteVault, {user.full_name}!", "success")
        return response

    return redirect(url_for("dashboard"))


# CONTROLS: Flask endpoint /logout for the logout feature.
@app.route("/logout")
def logout():
    """Logout current user."""
    user_id = str(session.get("user_id") or "")
    if user_id and session.get("email"):
        log_user_activity(
            {
                "user_id": user_id,
                "email": session.get("email"),
                "full_name": session.get("full_name"),
                "role": session.get("role", "student"),
            },
            "logout",
        )
    active_token = session.get("device_session_token")
    if user_id and active_token and not user_id.isdecimal():
        try:
            clear_active_session(user_id, active_token)
        except Exception:
            app.logger.exception("Could not clear the active device session on logout")

    # CONTROLS: Stores the auth session id value for the logout workflow.
    auth_session_id = (
        pending_auth_session_id(session.get("user_id"))
        if has_pending_onboarding_session()
        else None
    )
    if auth_session_id:
        try:
            delete_auth_session(auth_session_id)
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not remove the pending Supabase auth session")
    session.clear()
    flash("You have logged out successfully.", "success")
    return clear_auth_cookie(
        clear_signed_identity_cookies(redirect(url_for("home")))
    )



# ==================================================
# 6. DASHBOARD, FIND NOTES & UPLOAD ROUTES
# ==================================================


# CONTROLS: Flask endpoint /dashboard for the dashboard feature.
@app.route("/dashboard")
@login_required
def dashboard():
    """User Dashboard."""
    try:
        # CONTROLS: Stores the user value for the dashboard workflow.
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not load the dashboard user")
        db.session.rollback()
        # CONTROLS: Stores the user value for the dashboard workflow.
        user = None

    if user is None and not (session.get("user_id") and session.get("email")):
        return redirect(url_for("login"))

    # CONTROLS: Handles user value for the current NoteVault workflow.
    def user_value(name, default=None):
        if isinstance(user, dict):
            return user.get(name, default)
        return getattr(user, name, default) if user is not None else default

    # CONTROLS: Stores the selected academic branch code for the dashboard workflow.
    branch_code = (
        user_value("branch_code")
        or user_value("branch")
        or session.get("branch")
        or ""
    )
    # CONTROLS: Stores the dashboard user value for the dashboard workflow.
    dashboard_user = {
        "id": user_value("id", session.get("user_id")),
        "full_name": (
            user_value("full_name")
            or session.get("full_name")
            or "Student"
        ),
        "email": user_value("email") or session.get("email") or "",
        "branch": branch_code,
        "branch_code": branch_code,
        "semester": user_value("semester") or session.get("semester") or 0,
        "section": user_value("section") or session.get("section") or "",
        "role": user_value("role") or "student",
        "designation": user_value("designation") or session.get("designation") or "",
        "gender": normalize_gender(user_value("gender") or session.get("gender")),
        "points": user_value("points") or 0,
        "notes_count": user_value("notes_count") or 0,
        "teacher_status": (
            user_value("teacher_status")
            or session.get("teacher_status")
            or ""
        ),
        "is_verified": bool(user_value("is_verified")),
    }
    avatar_url = session.get("avatar_url")
    profile = None
    try:
        profile = get_user_profile(
            user_value("auth_user_id"),
            dashboard_user["email"],
        )
        if profile is not None:
            profile_role = str(profile.get("role") or "").strip().lower()
            teacher_status = str(
                profile.get("teacher_status") or ""
            ).strip().lower()
            dashboard_user["role"] = (
                "admin"
                if profile_role == "admin"
                else "teacher"
                if profile_role == "teacher" and teacher_status == "approved"
                else "student"
            )
            dashboard_user["teacher_status"] = teacher_status
            dashboard_user["is_verified"] = bool(profile.get("is_verified"))
            dashboard_user["full_name"] = (
                str(profile.get("full_name") or "").strip()
                or dashboard_user["full_name"]
            )
            dashboard_user["branch"] = profile.get("branch") or dashboard_user["branch"]
            dashboard_user["branch_code"] = dashboard_user["branch"]
            dashboard_user["semester"] = (
                parse_semester_number(profile.get("semester"))
                or dashboard_user["semester"]
            )
            dashboard_user["designation"] = (
                profile.get("designation") or dashboard_user["designation"]
            )
            dashboard_user["section"] = (
                profile.get("section") or dashboard_user["section"]
            )
            avatar_url = profile.get("avatar_url")
            dashboard_user["gender"] = normalize_gender(
                profile.get("gender") or dashboard_user["gender"]
            )
            session["gender"] = dashboard_user["gender"]
            if avatar_url:
                session["avatar_url"] = avatar_url
            else:
                session.pop("avatar_url", None)
    except Exception:
        app.logger.exception("Could not load the dashboard profile photo")
    if profile is None:
        dashboard_user["role"] = (
            "admin"
            if str(dashboard_user["email"]).strip().casefold()
            == ACTIVITY_ADMIN_EMAIL
            else "teacher"
            if dashboard_user["role"] == "teacher"
            and dashboard_user["teacher_status"] == "approved"
            else "student"
        )
    if str(dashboard_user["email"]).strip().casefold() == ACTIVITY_ADMIN_EMAIL:
        dashboard_user["role"] = "admin"
    dashboard_user["avatar_url"] = avatar_url
    branch_code = dashboard_user["branch_code"]
    role = dashboard_user["role"]
    branch_scope = note_branch_code(branch_code)
    semester_scope = semester_label(dashboard_user["semester"]) or "Sem 1"
    branch_alias = (
        "CV" if branch_scope == "CE"
        else "CE" if branch_scope == "CV"
        else branch_scope
    )
    announcement_branches = {branch_scope, branch_alias} - {""}
    dashboard_announcements = []
    if announcement_branches or role in {"teacher", "admin"}:
        if not _uses_supabase_announcements():
            try:
                candidates = (
                    Announcement.query
                    .order_by(Announcement.created_at.desc())
                    .limit(250)
                    .all()
                )
                student_section = str(dashboard_user["section"] or "")
                student_section = re.sub(
                    r"(?i)^section\s*", "", student_section
                ).strip().casefold()
                student_branch_values = {
                    str(normalize_branch(value) or value).strip().casefold()
                    for value in announcement_branches
                }
                student_semester = parse_semester_number(semester_scope)
                dashboard_announcements = []
                for item in candidates:
                    item_branch = normalize_branch(
                        getattr(item, "target_branch", None) or item.branch
                    ).casefold()
                    item_semester = getattr(item, "target_semester", None)
                    if not hasattr(item, "target_semester"):
                        item_semester = parse_semester_number(item.semester)
                    item_section = re.sub(
                        r"(?i)^section\s*",
                        "",
                        str(getattr(item, "target_section", "all") or "all"),
                    ).strip().casefold()
                    if (
                        item_branch not in {"", "all", "*"}
                        and item_branch not in student_branch_values
                    ):
                        continue
                    if item_semester and item_semester != student_semester:
                        continue
                    if item_section not in {"", "all", "*"} and item_section != student_section:
                        continue
                    dashboard_announcements.append(item)
                    if len(dashboard_announcements) >= 5:
                        break
            except Exception:
                app.logger.exception("Could not load matching class announcements")
                db.session.rollback()
                dashboard_announcements = []
        else:
            try:
                semester_number = parse_semester_number(semester_scope)
                if semester_number:
                    dashboard_announcements = list_class_announcements(
                        announcement_branches,
                        semester_number,
                        dashboard_user["section"],
                    )
            except Exception:
                app.logger.exception("Could not load matching Supabase announcements")
                dashboard_announcements = []

    teacher_stats = {
        "notes_published": 0,
        "verified_student_notes": 0,
        "open_note_requests": 0,
        "student_views_downloads": 0,
    }
    if role in {"teacher", "admin"} and user is not None:
        try:
            teacher_stats["notes_published"] = Note.query.filter_by(
                user_id=dashboard_user["id"]
            ).count()
        except Exception:
            app.logger.exception("Could not load teacher published-note count")
            db.session.rollback()
        try:
            teacher_stats["verified_student_notes"] = Note.query.filter(
                Note.branch.in_(announcement_branches),
                Note.uploader_role == "student",
                Note.is_teacher_verified.is_(True),
            ).count()
        except Exception:
            app.logger.exception("Could not load teacher verified-note count")
            db.session.rollback()
        try:
            teacher_stats["open_note_requests"] = NoteRequest.query.filter(
                NoteRequest.branch.in_(announcement_branches),
                NoteRequest.status == "open",
            ).count()
        except Exception:
            app.logger.exception("Could not load teacher open-request count")
            db.session.rollback()
        try:
            teacher_stats["student_views_downloads"] = (
                db.session.query(
                    func.coalesce(func.sum(Note.views + Note.student_downloads), 0)
                )
                .filter(
                    Note.branch.in_(announcement_branches),
                    Note.uploader_role == "student",
                )
                .scalar()
                or 0
            )
        except Exception:
            app.logger.exception("Could not load student note download count")
            db.session.rollback()

    teacher_students = []
    teacher_branch = note_branch_code(branch_code)
    requested_student_branch = request.args.get("student_branch", "").strip()
    student_filter_branch = (
        requested_student_branch
        or (
            teacher_branch
            if role == "teacher" and teacher_branch
            else "all"
        )
    )
    student_filter_semester = request.args.get("student_semester", "all").strip()
    student_filter_section = request.args.get("student_section", "all").strip()
    student_list_error = None
    if role in {"teacher", "admin"}:
        try:
            student_rows = list_student_profiles()
            for student in student_rows:
                student_branch = str(student.get("branch") or "").strip()
                normalized_student_branch = note_branch_code(student_branch)
                if (
                    role == "teacher"
                    and teacher_branch
                    and normalized_student_branch != teacher_branch
                ):
                    continue
                if (
                    student_filter_branch.casefold() not in {"", "all"}
                    and normalized_student_branch
                    != note_branch_code(student_filter_branch)
                ):
                    continue
                student_semester = parse_semester_number(student.get("semester"))
                student_section = re.sub(
                    r"(?i)^section\s*",
                    "",
                    str(student.get("section") or ""),
                ).strip()
                if (
                    student_filter_semester.casefold() not in {"", "all"}
                    and student_semester
                    != parse_semester_number(student_filter_semester)
                ):
                    continue
                if (
                    student_filter_section.casefold() not in {"", "all"}
                    and student_section.casefold()
                    != re.sub(
                        r"(?i)^section\s*",
                        "",
                        student_filter_section,
                    ).strip().casefold()
                ):
                    continue
                student["branch"] = student_branch
                student["semester_label"] = (
                    f"Sem {student_semester}" if student_semester else ""
                )
                student["section_label"] = (
                    f"Sec {student_section}" if student_section else ""
                )
                teacher_students.append(student)
        except Exception:
            app.logger.exception("Could not load students for teacher verification")
            student_list_error = "Student verification is temporarily unavailable."

    # CONTROLS: Stores the recent notes value for the dashboard workflow.
    recent_notes = []
    try:
        recent_notes_query = Note.query.filter_by(is_verified=True)
        student_branch = note_branch_code(branch_code)
        if student_branch:
            recent_notes_query = recent_notes_query.filter(
                note_branch_filter(
                    student_branch,
                    curriculum_subject_catalog(),
                    include_shared_subjects=True,
                )
            )
        # CONTROLS: Stores the recent note records value for the dashboard workflow.
        recent_note_records = (
            recent_notes_query
            .options(load_only(
                Note.id,
                Note.title,
                Note.uploader_role,
                Note.subject_code,
                Note.semester,
                Note.branch,
                Note.resource_type,
                Note.page_count,
                Note.user_id,
            ), selectinload(Note.uploader).load_only(User.id, User.full_name))
            .order_by(Note.created_at.desc())
            .all()
        )
    except Exception as exc:
        app.logger.exception(
            "Could not load recent dashboard notes (%s)",
            type(exc).__name__,
        )
        db.session.rollback()
        # CONTROLS: Stores the recent note records value for the dashboard workflow.
        recent_note_records = []
    # CONTROLS: Stores the recent note records value for the dashboard workflow.
    recent_note_records = list(recent_note_records or [])


    for note in recent_note_records:
        uploader = getattr(note, "uploader", None)
        # CONTROLS: Stores the note data value for the dashboard workflow.
        note_data = {
            "id": getattr(note, "id", None),
            "title": getattr(note, "title", "") or "",
            "uploader_role": getattr(note, "uploader_role", "student") or "student",
            "uploader_name": getattr(uploader, "full_name", "") or "Anonymous",
            "subject_code": getattr(note, "subject_code", "") or "",
            "semester": getattr(note, "semester", "") or "",
            "branch": getattr(note, "branch", "") or "",
            "resource_type": getattr(note, "resource_type", "") or "",
            "page_count": getattr(note, "page_count", 0) or 0,
            "user_id": getattr(note, "user_id", None),
        }
        recent_notes.append(note_data)

    recent_rating_summaries = note_rating_summaries(
        [note["id"] for note in recent_notes],
        user,
    )
    for note_data in recent_notes:
        summary = recent_rating_summaries.get(note_data["id"], {})
        note_data["average_rating"] = summary.get("average_rating", 0)
        note_data["rating_count"] = summary.get("rating_count", 0)
        note_data["user_rating"] = summary.get("user_rating", 0)

    # CONTROLS: Stores the my notes value for the dashboard workflow.
    my_notes = []
    # CONTROLS: Stores the my uploads count value for the dashboard workflow.
    my_uploads_count = 0
    available_notes_count = 0
    try:
        available_notes_count = count_active_notes()
    except Exception as exc:
        app.logger.exception(
            "Could not load available Supabase dashboard notes (%s)",
            type(exc).__name__,
        )
        db.session.rollback()

    if dashboard_user["email"]:
        try:
            # Use the same normalized active uploader index as Top Contributors.
            my_uploads_count = len(
                get_notes_for_uploader(dashboard_user["email"])["note_ids"]
            )
        except Exception as exc:
            app.logger.exception(
                "Could not load the user's active dashboard upload count (%s)",
                type(exc).__name__,
            )
            db.session.rollback()

    if user is not None and dashboard_user["id"] is not None:
        try:
            # CONTROLS: Stores the my notes value for the dashboard workflow.
            my_notes = (
                Note.query.filter_by(user_id=dashboard_user["id"])
                .options(load_only(
                    Note.id,
                    Note.title,
                    Note.uploader_role,
                    Note.subject_code,
                    Note.branch,
                    Note.semester,
                    Note.module_number,
                ))
                .order_by(Note.created_at.desc())
                .limit(50)
                .all()
            )
        except Exception as exc:
            app.logger.exception(
                "Could not load the user's dashboard notes (%s)",
                type(exc).__name__,
            )
            db.session.rollback()
            # CONTROLS: Stores the my notes value for the dashboard workflow.
            my_notes = []
    # CONTROLS: Stores the my notes value for the dashboard workflow.
    my_notes = list(my_notes or [])
    # CONTROLS: Stores the notes count value for the dashboard workflow.
    dashboard_user["notes_count"] = my_uploads_count

    try:
        # CONTROLS: Stores the values for the top contributors value, the contributor error value for the dashboard workflow.
        top_contributors, contributor_error = contributor_data()
        top_contributors = top_contributors[:3]
    except Exception as exc:
        app.logger.exception(
            "Could not load dashboard leaderboard (%s)",
            type(exc).__name__,
        )
        # CONTROLS: Stores the top contributors value for the dashboard workflow.
        top_contributors = []
        # CONTROLS: Stores the contributor error value for the dashboard workflow.
        contributor_error = "Top contributors are temporarily unavailable."

    try:
        contributor_rating_summaries = get_contributor_rating_summaries(top_contributors)
    except Exception:
        app.logger.exception("Could not load optional contributor rating summaries")
        contributor_rating_summaries = {}
    for contributor in top_contributors:
        if isinstance(contributor, dict):
            contributor.pop("note_ids", None)

    try:
        open_note_requests = list_open_note_requests(limit=6)
        request_panel_error = ""
    except Exception:
        app.logger.exception("Could not load shared open note requests")
        open_note_requests = []
        request_panel_error = "Requested notes are temporarily unavailable."

    total_uploads_count = 0
    try:
        total_uploads_count = Note.query.count()
    except Exception as exc:
        app.logger.exception(
            "Could not load total dashboard uploads (%s)",
            type(exc).__name__,
        )
        db.session.rollback()

    ai_ready_notes_count = 0
    try:
        ai_ready_notes_count = Note.query.filter(
            Note.is_verified.is_(True),
            Note.content_type.in_(
                (
                    "application/pdf",
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document",
                )
            ),
        ).count()
    except Exception as exc:
        app.logger.exception(
            "Could not load AI-ready dashboard notes (%s)",
            type(exc).__name__,
        )
        db.session.rollback()

    return render_template(
        "dashboard.html",
        user=dashboard_user,
        recent_notes=recent_notes,
        my_notes=my_notes,
        my_uploads_count=my_uploads_count,
        available_notes_count=available_notes_count,
        total_uploads_count=total_uploads_count,
        ai_ready_notes_count=ai_ready_notes_count,
        top_contributors=top_contributors,
        contributor_rating_summaries=contributor_rating_summaries,
        rating_summaries=recent_rating_summaries,
        current_user=user,
        contributor_error=contributor_error,
        open_note_requests=open_note_requests,
        request_panel_error=request_panel_error,
        dashboard_announcements=dashboard_announcements,
        teacher_stats=teacher_stats,
        teacher_students=teacher_students,
        student_list_error=student_list_error,
        student_filter_branch=student_filter_branch,
        student_filter_semester=student_filter_semester,
        student_filter_section=student_filter_section,
        branches=BRANCHES_DATA,
    )


@app.route("/admin/activity")
@login_required
def admin_activity():
    _require_activity_admin()
    try:
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,full_name,email,role,teacher_status,branch,semester,"
            "section,designation",
        )
        activities = _fetch_supabase_rows(
            "user_activity",
            "user_id,created_at",
            order_by="created_at",
        )
    except Exception as exc:
        app.logger.exception(
            "Could not load the admin user activity page (%s)",
            type(exc).__name__,
        )
        return "User activity is temporarily unavailable.", 503

    activity_summary = {}
    for activity in activities:
        user_id = str(activity.get("user_id") or "")
        if not user_id:
            continue
        summary = activity_summary.setdefault(
            user_id,
            {"count": 0, "last_active": activity.get("created_at")},
        )
        summary["count"] += 1

    users = []
    pending_teacher_approvals = []
    for profile in profiles:
        user_id = str(profile.get("user_id") or "")
        summary = activity_summary.get(user_id, {})
        teacher_status = str(profile.get("teacher_status") or "").strip().lower()
        if teacher_status == "pending":
            pending_teacher_approvals.append(profile)
        users.append({
            "user_id": user_id,
            "full_name": str(profile.get("full_name") or "Unnamed user"),
            "email": str(profile.get("email") or ""),
            "role": (
                "teacher"
                if (
                    str(profile.get("role") or "").strip().casefold() == "teacher"
                    and teacher_status == "approved"
                )
                else "admin"
                if str(profile.get("role") or "").strip().casefold() == "admin"
                else "student"
            ),
            "last_active": summary.get("last_active"),
            "actions_count": summary.get("count", 0),
        })
    users.sort(key=lambda item: (item["full_name"].casefold(), item["email"].casefold()))
    pending_teacher_approvals.sort(
        key=lambda profile: str(profile.get("full_name") or "").casefold()
    )
    return render_template(
        "admin_activity.html",
        users=users,
        pending_teacher_approvals=pending_teacher_approvals,
    )


@app.route("/admin/approvals")
@login_required
def admin_approvals():
    _require_activity_admin()
    try:
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,full_name,email,branch,designation,teacher_status,"
            "created_at,role",
            order_by="created_at",
        )
    except Exception as exc:
        app.logger.exception(
            "Could not load teacher approvals (%s)",
            type(exc).__name__,
        )
        return "Teacher approvals are temporarily unavailable.", 503

    pending = []
    approved = []
    for profile in profiles:
        status = str(profile.get("teacher_status") or "").strip().casefold()
        role = str(profile.get("role") or "").strip().casefold()
        if status == "pending":
            pending.append(profile)
        elif status == "approved" and role == "teacher":
            approved.append(profile)
    return render_template(
        "admin_approvals.html",
        pending_teacher_approvals=pending,
        approved_teachers=approved,
    )


def _update_local_user_role(auth_user_id, role):
    local_user = User.query.filter_by(auth_user_id=str(auth_user_id)).first()
    if local_user:
        local_user.role = role
        db.session.commit()


@app.route("/admin/teachers/<user_id>/approve", methods=["POST"])
@login_required
def approve_teacher(user_id):
    _require_activity_admin()
    if request.form.get("action") != "approve":
        flash("Choose Approve Teacher before submitting.", "error")
        return redirect(url_for("admin_approvals"))
    try:
        normalized_user_id = str(uuid.UUID(user_id))
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,role,teacher_status",
            user_id=normalized_user_id,
        )
        if not profiles or profiles[0].get("teacher_status") != "pending":
            abort(404)
        actor_id = _user_value(get_current_user(), "auth_user_id")
        try:
            verified_by = str(uuid.UUID(str(actor_id))) if actor_id else None
        except (TypeError, ValueError, AttributeError):
            verified_by = None
        updated = update_user_profile_admin(
            normalized_user_id,
            {
                "role": "teacher",
                "teacher_status": "approved",
                "is_verified": True,
                "verified_by": verified_by,
            },
        )
        if not updated:
            abort(404)
        try:
            update_auth_user_metadata(
                normalized_user_id,
                {
                    "role": "teacher",
                    "requested_role": "teacher",
                    "teacher_status": "approved",
                },
            )
        except Exception:
            app.logger.exception("Could not synchronize approved teacher metadata")
        _update_local_user_role(normalized_user_id, "teacher")
    except Exception as error:
        if getattr(error, "code", None) == 404:
            raise
        db.session.rollback()
        app.logger.exception("Could not approve teacher account")
        flash("Teacher approval is temporarily unavailable.", "error")
        return redirect(url_for("admin_approvals")), 503
    try:
        create_user_notification(
            normalized_user_id,
            "Teacher Account Approved",
            "Your teacher account has been approved! Teacher tools are now unlocked.",
            "/dashboard",
        )
    except Exception:
        app.logger.exception("Could not notify the approved teacher")
        flash(
            "Teacher account approved, but the notification could not be sent.",
            "warning",
        )
        return redirect(url_for("admin_approvals"))
    flash("Teacher account approved.", "success")
    return redirect(url_for("admin_approvals"))


@app.route("/admin/teachers/<user_id>/reject", methods=["POST"])
@login_required
def reject_teacher(user_id):
    _require_activity_admin()
    if request.form.get("action") != "reject":
        flash("Choose Reject Teacher before submitting.", "error")
        return redirect(url_for("admin_approvals"))
    try:
        normalized_user_id = str(uuid.UUID(user_id))
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,role,teacher_status",
            user_id=normalized_user_id,
        )
        if not profiles or profiles[0].get("teacher_status") != "pending":
            abort(404)
        updated = update_user_profile_admin(
            normalized_user_id,
            {
                "role": "student",
                "teacher_status": "rejected",
                "is_verified": False,
                "verified_by": None,
            },
        )
        if not updated:
            abort(404)
        try:
            update_auth_user_metadata(
                normalized_user_id,
                {
                    "role": "student",
                    "requested_role": "teacher",
                    "teacher_status": "rejected",
                },
            )
        except Exception:
            app.logger.exception("Could not synchronize rejected teacher metadata")
        _update_local_user_role(normalized_user_id, "student")
    except Exception as error:
        if getattr(error, "code", None) == 404:
            raise
        db.session.rollback()
        app.logger.exception("Could not reject teacher account")
        flash("Teacher request could not be rejected. Please try again.", "error")
        return redirect(url_for("admin_approvals")), 503
    flash("Teacher request rejected.", "success")
    return redirect(url_for("admin_approvals"))


@app.route("/admin/teachers/<user_id>/revoke", methods=["POST"])
@login_required
def revoke_teacher(user_id):
    _require_activity_admin()
    if request.form.get("action") != "revoke":
        flash("Choose Revoke before submitting.", "error")
        return redirect(url_for("admin_approvals"))
    try:
        normalized_user_id = str(uuid.UUID(user_id))
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,role,teacher_status",
            user_id=normalized_user_id,
        )
        if (
            not profiles
            or str(profiles[0].get("role") or "").strip().casefold() != "teacher"
            or str(profiles[0].get("teacher_status") or "").strip().casefold()
            != "approved"
        ):
            abort(404)
        updated = update_user_profile_admin(
            normalized_user_id,
            {
                "role": "student",
                "teacher_status": "rejected",
                "is_verified": False,
                "verified_by": None,
            },
        )
        if not updated:
            abort(404)
        try:
            update_auth_user_metadata(
                normalized_user_id,
                {
                    "role": "student",
                    "requested_role": "teacher",
                    "teacher_status": "rejected",
                },
            )
        except Exception:
            app.logger.exception("Could not synchronize revoked teacher metadata")
        _update_local_user_role(normalized_user_id, "student")
    except Exception as error:
        if getattr(error, "code", None) == 404:
            raise
        db.session.rollback()
        app.logger.exception("Could not revoke teacher approval")
        flash("Teacher access could not be revoked. Please try again.", "error")
        return redirect(url_for("admin_approvals")), 503
    flash("Teacher access revoked.", "success")
    return redirect(url_for("admin_approvals"))


@app.route("/admin/activity/<user_id>")
@login_required
def admin_activity_detail(user_id):
    _require_activity_admin()
    try:
        normalized_user_id = str(uuid.UUID(user_id))
    except (AttributeError, TypeError, ValueError):
        abort(404)

    try:
        profiles = _fetch_supabase_rows(
            "user_profiles",
            "user_id,full_name,email,role",
            user_id=normalized_user_id,
        )
        activities = _fetch_supabase_rows(
            "user_activity",
            "id,user_id,user_email,user_name,role,action,details,created_at",
            user_id=normalized_user_id,
            order_by="created_at",
        )
    except Exception as exc:
        app.logger.exception(
            "Could not load activity for user %s (%s)",
            normalized_user_id,
            type(exc).__name__,
        )
        return "User activity is temporarily unavailable.", 503

    if not profiles:
        abort(404)
    profile = profiles[0]
    for activity in activities:
        activity["action_label"] = (
            str(activity.get("action") or "activity")
            .replace("_", " ")
            .strip()
            .title()
        )
        activity["role_label"] = (
            "Teacher"
            if str(activity.get("role") or "").strip().casefold() == "teacher"
            else "Student"
        )
    return render_template(
        "admin_activity_detail.html",
        user=profile,
        activities=activities,
    )


@app.route("/announcements", methods=["POST"])
@login_required
def post_announcement():
    teacher = get_current_user()
    if not teacher or not _is_approved_teacher(teacher):
        abort(403)

    target_branch_value = request.form.get(
        "target_branch", request.form.get("branch", "all")
    ).strip()
    target_semester_value = request.form.get(
        "target_semester", request.form.get("semester", "all")
    ).strip()
    target_section_value = request.form.get("target_section", "all").strip()
    target_branch = (
        "all"
        if target_branch_value.casefold() in {"", "all", "*"}
        else normalize_branch(target_branch_value)
    )
    target_semester = (
        None
        if target_semester_value.casefold() in {"", "all", "*"}
        else parse_semester_number(target_semester_value)
    )
    target_section = (
        "all"
        if target_section_value.casefold() in {"", "all", "*"}
        else re.sub(r"(?i)^section\s*", "", target_section_value).strip().upper()
    )
    message = " ".join(request.form.get("message", "").split())
    allowed_branches = {branch_info["code"] for branch_info in BRANCHES_DATA}
    branch_is_valid = target_branch == "all" or target_branch in allowed_branches
    section_is_valid = target_section in {"all", "A", "B", "C", "D"}
    semester_is_valid = (
        target_semester is None or 1 <= target_semester <= 8
    )
    if (
        not branch_is_valid
        or not section_is_valid
        or not semester_is_valid
        or len(message) < 3
        or len(message) > 280
    ):
        flash("Choose valid announcement targets and enter a message under 280 characters.", "error")
        return redirect(url_for("dashboard"))

    try:
        teacher_branch = note_branch_code(
            _user_value(teacher, "branch_code") or _user_value(teacher, "branch")
        )
        teacher_semester = parse_semester_number(_user_value(teacher, "semester"))
        legacy_branch = (
            teacher_branch if target_branch == "all" else target_branch
        ) or "ALL"
        legacy_semester = target_semester or teacher_semester or 1
        legacy_semester_label = f"Sem {legacy_semester}"
        if not _uses_supabase_announcements():
            announcement = Announcement(
                teacher_id=teacher.id,
                branch=legacy_branch,
                semester=legacy_semester_label,
                target_branch=target_branch,
                target_semester=target_semester,
                target_section=target_section,
                message=message,
            )
            db.session.add(announcement)
            db.session.commit()
        else:
            teacher_auth_id = (
                teacher.get("auth_user_id") if isinstance(teacher, dict)
                else getattr(teacher, "auth_user_id", None)
            )
            if not teacher_auth_id:
                raise ValueError("Teacher Supabase identity is missing.")
            create_class_announcement(
                teacher_auth_id,
                legacy_branch,
                legacy_semester,
                message,
                target_branch=target_branch,
                target_semester=target_semester,
                target_section=target_section,
            )
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save teacher announcement")
        flash("Your announcement could not be posted. Please try again.", "error")
        return redirect(url_for("dashboard"))

    flash("Class announcement posted.", "success")
    return redirect(url_for("dashboard"))


@app.route(
    "/teacher/students/<student_id>/verification",
    methods=["POST"],
)
@login_required
def set_student_verification(student_id):
    teacher = get_current_user()
    if not teacher or not _is_approved_teacher(teacher):
        abort(403)
    try:
        normalized_student_id = str(uuid.UUID(student_id))
        student_profile = get_user_profile(normalized_student_id)
        if (
            not student_profile
            or str(student_profile.get("role") or "").strip().casefold()
            != "student"
        ):
            abort(404)
        teacher_is_admin = _is_admin_user(teacher)
        teacher_branch = note_branch_code(
            _user_value(teacher, "branch_code")
            or _user_value(teacher, "branch")
        )
        student_branch = note_branch_code(student_profile.get("branch"))
        if (
            not teacher_is_admin
            and teacher_branch
            and teacher_branch != student_branch
        ):
            abort(403)

        action = str(request.form.get("action") or "").strip().lower()
        if action not in {"verify", "revoke"}:
            flash(
                "Choose Verify Student or Revoke before submitting.",
                "error",
            )
            return redirect(url_for("dashboard", **{
                "student_branch": request.form.get("student_branch", "all"),
                "student_semester": request.form.get("student_semester", "all"),
                "student_section": request.form.get("student_section", "all"),
            }))
        actor_id = _user_value(teacher, "auth_user_id") or session.get("user_id")
        if action == "verify":
            try:
                verified_by = str(uuid.UUID(str(actor_id)))
            except (TypeError, ValueError, AttributeError):
                if not teacher_is_admin:
                    abort(403)
                verified_by = None
            updates = {"is_verified": True, "verified_by": verified_by}
        else:
            updates = {"is_verified": False, "verified_by": None}
        updated = update_user_profile_admin(normalized_student_id, updates)
        if not updated:
            abort(404)
    except Exception as error:
        if getattr(error, "code", None) in {400, 403, 404}:
            raise
        app.logger.exception("Could not update student verification status")
        flash("Student verification is temporarily unavailable.", "error")
        return redirect(url_for("dashboard")), 503

    flash(
        "Student verified." if action == "verify" else "Student verification revoked.",
        "success",
    )
    return redirect(url_for("dashboard", **{
        "student_branch": request.form.get("student_branch", "all"),
        "student_semester": request.form.get("student_semester", "all"),
        "student_section": request.form.get("student_section", "all"),
    }))


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    current_user = get_current_user()
    if not current_user:
        session.clear()
        flash("Please sign in to manage your account.", "error")
        return redirect(url_for("login"))

    def user_value(name, default=None):
        if isinstance(current_user, dict):
            return current_user.get(name, default)
        return getattr(current_user, name, default)

    user_id = str(session.get("user_id") or "")
    email = str(user_value("email") or session.get("email") or "").strip().lower()
    try:
        profile = get_user_profile(user_id, email)
    except Exception:
        app.logger.exception("Could not load the user's Settings profile")
        profile = None

    if request.method == "POST":
        profile_role = str((profile or {}).get("role") or "student").strip().lower()
        teacher_status = str(
            (profile or {}).get("teacher_status")
            or user_value("teacher_status")
            or ""
        ).strip().lower()
        preserve_admin = profile_role == "admin"
        teacher_approved = (
            profile_role == "teacher" and teacher_status == "approved"
        )
        role = (
            "admin"
            if preserve_admin
            else "teacher"
            if teacher_approved or teacher_status in {"pending", "rejected"}
            else "student"
        )
        full_name = request.form.get("full_name", "").strip()
        branch = request.form.get("branch", "").strip().upper()
        semester = parse_semester_number(request.form.get("semester"))
        section = request.form.get("section", "").strip()
        designation = request.form.get("designation", "").strip()[:100]
        gender = normalize_gender(
            (profile or {}).get("gender")
            or user_value("gender")
            or session.get("gender")
        )
        allowed_branches = {item["code"] for item in BRANCHES_DATA}
        if (
            not full_name
            or len(full_name) > 100
            or (role == "student" and branch not in allowed_branches)
            or (branch and branch not in allowed_branches)
            or not semester
            or (role == "student" and section not in SECTION_OPTIONS)
        ):
            flash("Enter a name and choose a valid branch, semester, and section.", "error")
            return redirect(url_for("settings"))

        updated_profile = {
            "user_id": (profile or {}).get("user_id") or user_id,
            "email": (profile or {}).get("email") or email,
            "full_name": full_name,
            "branch": branch or None,
            "semester": semester,
            "academic_year": academic_year_for_semester(semester),
            "section": section,
            "role": role,
            "teacher_status": teacher_status or "not_requested",
            "is_verified": bool((profile or {}).get("is_verified")),
            "designation": designation or None,
            "gender": gender,
            "onboarding_completed": True,
        }
        if profile and profile.get("avatar_url"):
            updated_profile["avatar_url"] = profile["avatar_url"]

        try:
            if user_id.isdecimal():
                local_user = db.session.get(User, int(user_id))
                if not local_user:
                    raise ValueError("Your local account could not be found.")
                local_user.full_name = full_name
                local_user.branch_code = branch or None
                local_user.semester = semester
                local_user.academic_year = updated_profile["academic_year"]
                local_user.designation = updated_profile["designation"]
                local_user.gender = gender
                db.session.commit()
                effective_role = local_user.role
            else:
                save_user_profile(
                    updated_profile,
                    teacher_approved=teacher_approved,
                    preserve_admin=preserve_admin,
                )
                local_user = _local_user_from_profile(
                    {
                        **updated_profile,
                        "teacher_status": teacher_status or "not_requested",
                        "is_verified": (profile or {}).get("is_verified", False),
                    },
                    user_id,
                    email,
                )
                effective_role = local_user.role
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "error")
            return redirect(url_for("settings"))
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save the user's Settings profile")
            flash("Could not save your profile changes. Please try again.", "error")
            return redirect(url_for("settings"))

        local_user_id = (
            int(user_id)
            if user_id.isdecimal()
            else user_value("id")
        )
        response = set_auth_session(
            redirect(url_for("settings")),
            user_id,
            email,
            full_name,
            normalize_community_branch(branch) if branch else None,
            semester=semester,
            section=section,
            onboarding_complete=True,
            local_user_id=local_user_id,
            role=effective_role,
            academic_year=updated_profile["academic_year"],
            designation=designation or None,
            preserve_device_session=True,
            gender=gender,
            teacher_status=teacher_status or "not_requested",
        )
        set_signed_identity_cookies(
            response,
            user_id,
            email,
            full_name,
            role=effective_role,
            gender=gender,
            requested_role=(
                "teacher" if teacher_status in {"pending", "rejected"} else "student"
            ),
            teacher_status=teacher_status or "not_requested",
        )
        flash("Your profile changes have been saved.", "success")
        return response

    settings_profile = {
        "full_name": (profile or {}).get("full_name") or user_value("full_name") or "",
        "email": (profile or {}).get("email") or email,
        "branch": (profile or {}).get("branch") or user_value("branch_code") or "",
        "semester": parse_semester_number(
            (profile or {}).get("semester") or user_value("semester")
        ) or 1,
        "section": (profile or {}).get("section") or session.get("section") or "",
        "role": (profile or {}).get("role") or user_value("role") or "student",
        "designation": (profile or {}).get("designation") or user_value("designation") or "",
        "gender": normalize_gender(
            (profile or {}).get("gender") or user_value("gender")
        ),
        "avatar_url": (profile or {}).get("avatar_url") or session.get("avatar_url"),
    }

    active_session = None
    if getattr(g, "_active_device_session_checked", False):
        active_session = getattr(g, "_active_device_session_info", None)
    else:
        try:
            active_session = get_active_session_info(user_id)
        except Exception:
            app.logger.exception("Could not load active device details for Settings")
    device_info = (
        (active_session or {}).get("active_device_info")
        or session.get("active_device_info")
        or current_device_label()
    )
    last_login_at = (
        (active_session or {}).get("last_login_at")
        or session.get("last_login_at")
        or ""
    )
    last_login_display = "Not available"
    if last_login_at:
        try:
            parsed_login = datetime.fromisoformat(str(last_login_at).replace("Z", "+00:00"))
            if parsed_login.tzinfo is None:
                parsed_login = parsed_login.replace(tzinfo=timezone.utc)
            last_login_display = parsed_login.astimezone(timezone.utc).strftime(
                "%b %d, %Y at %I:%M %p UTC"
            )
        except (TypeError, ValueError):
            last_login_display = str(last_login_at)

    return render_template(
        "settings.html",
        settings_profile=settings_profile,
        branches=BRANCHES_DATA,
        semester_options=range(1, 9),
        section_options=SECTION_OPTIONS,
        device_info=device_info,
        last_login_at=last_login_at,
        last_login_display=last_login_display,
        single_device_lock_available=bool(active_session),
    )


@app.route("/settings/delete", methods=["POST"])
@login_required
def delete_account():
    current_user = get_current_user()
    user_id = str(session.get("user_id") or "")
    if not current_user or not user_id:
        session.clear()
        return redirect(url_for("login"))

    if not user_id.isdecimal():
        try:
            delete_supabase_user(user_id)
        except Exception:
            app.logger.exception("Could not delete the Supabase account")
            flash("Your account could not be deleted. Please contact support.", "error")
            return redirect(url_for("settings"))

    try:
        local_user_id = session.get("local_user_id")
        local_user = (
            db.session.get(User, int(local_user_id))
            if local_user_id is not None
            else None
        )
        if local_user:
            db.session.query(PersonalNote).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(Rating).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(Upvote).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(SyllabusProgress).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(NoteRequest).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(CommunityReply).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            db.session.query(CommunityLike).filter_by(user_id=local_user.id).delete(
                synchronize_session=False
            )
            for post in CommunityPost.query.filter_by(user_id=local_user.id).all():
                db.session.delete(post)

            local_user.full_name = "Deleted Account"
            local_user.email = (
                f"deleted-{local_user.id}-{uuid.uuid4().hex}@deleted.invalid"
            )
            local_user.password_hash = generate_password_hash(secrets.token_urlsafe(32))
            local_user.auth_user_id = None
            local_user.branch_code = None
        db.session.query(SupabaseAuthSession).filter_by(
            supabase_user_id=user_id
        ).delete(synchronize_session=False)
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not remove local data for the deleted account")
        session.clear()
        flash("Your sign-in was removed, but some local account data could not be cleared.", "error")
        response = redirect(url_for("login"))
        return clear_auth_cookie(clear_signed_identity_cookies(response))

    session.clear()
    flash(
        "Your account has been deleted. Your shared notes remain available without your profile details.",
        "success",
    )
    response = redirect(url_for("home"))
    return clear_auth_cookie(clear_signed_identity_cookies(response))


# CONTROLS: Uploads and saves the current user's profile avatar.
@app.route("/profile/avatar", methods=["POST"])
@login_required
def upload_profile_avatar():
    try:
        current_user = get_current_user()
    except Exception:
        app.logger.exception("Could not load the profile avatar user")
        return jsonify({"error": "Could not verify your account."}), 503
    if not current_user:
        return jsonify({"error": "Please sign in to change your profile picture."}), 401

    def current_user_value(name):
        if isinstance(current_user, dict):
            return current_user.get(name)
        return getattr(current_user, name, None)

    avatar_file = request.files.get("avatar")
    if avatar_file is None or not avatar_file.filename:
        return jsonify({"error": "Choose a profile picture to upload."}), 400

    try:
        profile = get_user_profile(
            current_user_value("auth_user_id"),
            current_user_value("email"),
        )
    except Exception:
        app.logger.exception("Could not find the Supabase profile for an avatar upload")
        return jsonify({"error": "Could not load your Supabase profile."}), 503
    if not profile or not profile.get("user_id"):
        return jsonify({"error": "Your Supabase profile could not be found."}), 404

    profile_user_id = str(profile["user_id"])
    try:
        avatar_bytes = avatar_file.stream.read(MAX_AVATAR_FILE_SIZE_BYTES + 1)
        avatar_url = upload_avatar(
            profile_user_id,
            avatar_file.filename,
            avatar_bytes,
            avatar_file.mimetype,
        )
        update_user_avatar(profile_user_id, avatar_url)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        app.logger.exception(
            "Could not save profile avatar for Supabase user %s",
            profile_user_id,
        )
        detail = str(error).strip()
        message = "Could not save your profile picture. Please try again."
        if detail:
            message = f"{message} Server detail: {detail[:240]}"
        return jsonify({"error": message}), 502

    session["avatar_url"] = avatar_url
    return jsonify({"success": True, "avatar_url": avatar_url})


# CONTROLS: Handles syllabus completion for user for the current NoteVault workflow.
def syllabus_completion_for_user(user):
    # CONTROLS: Stores the subjects query value for the syllabus completion for user workflow.
    subjects_query = Subject.query
    if user.branch_code:
        # CONTROLS: Stores the subjects query value for the syllabus completion for user workflow.
        subjects_query = subjects_query.filter_by(
            branch_code=curriculum_branch_code(user.branch_code)
        )
    # CONTROLS: Stores the subjects value for the syllabus completion for user workflow.
    subjects = subjects_query.all()
    # CONTROLS: Stores the total modules value for the syllabus completion for user workflow.
    total_modules = sum(subject.modules.count() for subject in subjects)
    if total_modules == 0:
        return {"completed": 0, "total": 0, "percent": 0}


    # CONTROLS: Stores the subject codes value for the syllabus completion for user workflow.
    subject_codes = [subject.code for subject in subjects]
    # CONTROLS: Stores the completed value for the syllabus completion for user workflow.
    completed = SyllabusProgress.query.filter(
        SyllabusProgress.user_id == user.id,
        SyllabusProgress.subject_code.in_(subject_codes),
        SyllabusProgress.completed.is_(True),
    ).count()
    return {
        "completed": completed,
        "total": total_modules,
        "percent": round(completed * 100 / total_modules),
    }


# CONTROLS: Flask endpoint /find-notes, /notes for the find notes feature.
@app.route("/find-notes")
@app.route("/notes", endpoint="notes_catalog")
@login_required
def find_notes():
    """Filter the active RRCE catalog indexed in Supabase."""
    try:
        # CONTROLS: Stores the user value for the find notes workflow.
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Find Notes")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    # CONTROLS: Stores the selected academic branch for the find notes workflow.
    requested_branch = request.args.get("branch", "").strip()
    selected_branch = normalize_branch(requested_branch) or ""
    show_all_branches = not selected_branch
    # CONTROLS: Stores the selected academic semester for the find notes workflow.
    selected_semester = semester_label(request.args.get("semester")) or ""
    # CONTROLS: Stores the available branch and subject choices for the find notes workflow.
    subject_catalog = curriculum_subject_catalog()
    student_branch = note_branch_code(
        getattr(user, "branch_code", None)
        or getattr(user, "branch", None)
        or session.get("branch")
    ) if user else ""
    uploader_filter = request.args.get("uploader", "").strip()
    uploader_id_filter = request.args.get("uploader_id", "").strip()
    has_uploader_filter = bool(uploader_filter or uploader_id_filter)
    display_branch = selected_branch
    # CONTROLS: Stores the subject choices value for the find notes workflow.
    subject_choices = subject_choices_for(
        subject_catalog, display_branch or None, selected_semester or None
    )
    # CONTROLS: Stores the selected subject code value for the find notes workflow.
    selected_subject_code = (
        request.args.get("subject", "")
        or request.args.get("subject_code", "")
    ).strip().upper()
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        # CONTROLS: Stores the selected subject code value for the find notes workflow.
        selected_subject_code = ""
    selected_note_type = normalize_note_type(
        request.args.get("note_type")
    )
    selected_module = request.args.get("module_number", "").strip()
    valid_modules = [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]
    if selected_module not in valid_modules:
        selected_module = ""
    selected_resource = normalize_resource_type(request.args.get("resource_type")) or ""
    sort_by = request.args.get("sort", "").strip().lower()
    if sort_by not in ("newest", "upvotes"):
        sort_by = ""
    # CONTROLS: Stores the uploader name value for the find notes workflow.
    uploader_name = ""
    # CONTROLS: Stores the uploader note ids value for the find notes workflow.
    uploader_note_ids = None
    if uploader_id_filter:
        try:
            uploader_notes = get_notes_for_user_id(uploader_id_filter)
            uploader_name = uploader_notes["name"]
            uploader_note_ids = uploader_notes["note_ids"]
        except Exception:
            app.logger.exception("Could not load notes for the selected contributor")
            return "Could not load this contributor's notes. Please try again.", 503
    elif uploader_filter:
        try:
            # CONTROLS: Stores the uploader notes value for the find notes workflow.
            uploader_notes = get_notes_for_uploader(uploader_filter)
            # CONTROLS: Stores the uploader name value for the find notes workflow.
            uploader_name = uploader_notes["name"]
            # CONTROLS: Stores the uploader note ids value for the find notes workflow.
            uploader_note_ids = uploader_notes["note_ids"]
        except Exception:
            app.logger.exception("Could not load notes for the selected contributor")
            return "Could not load this contributor's notes. Please try again.", 503

    try:
        catalog_records = get_active_note_records()
    except Exception:
        app.logger.exception("Could not load the shared Supabase note catalog")
        return "Could not load the notes catalog. Please try again.", 503
    catalog_ids = {
        int(record["note_id"])
        for record in catalog_records
        if isinstance(record, dict) and str(record.get("note_id", "")).isdigit()
    }

    try:
        # CONTROLS: Stores the query value for the find notes workflow.
        query = Note.query
        if catalog_ids:
            query = query.filter(Note.id.in_(catalog_ids))
        if not has_uploader_filter:
            query = query.filter_by(is_verified=True)
        if uploader_note_ids is not None:
            # CONTROLS: Stores the query value for the find notes workflow.
            query = query.filter(Note.id.in_(uploader_note_ids))
        if selected_branch:
            # CONTROLS: Stores the query value for the find notes workflow.
            query = query.filter(
                note_branch_filter(
                    selected_branch,
                    subject_catalog,
                    include_shared_subjects=(
                        not has_uploader_filter and selected_branch == student_branch
                    ),
                )
            )
        if selected_semester:
            # CONTROLS: Stores the query value for the find notes workflow.
            query = query.filter_by(semester=selected_semester)
        if selected_module:
            query = query.filter_by(module_number=selected_module)
        if selected_resource:
            query = query.filter_by(resource_type=selected_resource)
        if selected_subject_code:
            # CONTROLS: Stores the query value for the find notes workflow.
            shared_subject_codes = matching_curriculum_subject_codes(
                selected_subject_code,
                subject_catalog,
                display_branch or None,
            )
            query = query.filter(Note.subject_code.in_(sorted(shared_subject_codes)))
        if selected_note_type == "student_note":
            query = query.filter(
                func.lower(func.trim(Note.uploader_role)) == "student",
                func.lower(func.trim(Note.resource_type)) == "study notes",
            )
        elif selected_note_type == "faculty_note":
            query = query.filter(
                func.lower(func.trim(Note.uploader_role)) == "teacher",
                func.lower(func.trim(Note.resource_type)) == "study notes",
            )
        elif selected_note_type == "pyq":
            query = query.filter(func.lower(func.trim(Note.resource_type)).like("%pyq%"))
        elif selected_note_type == "handwritten":
            query = query.filter(
                func.lower(func.trim(Note.resource_type)).like("%handwritten%")
            )
        elif selected_note_type == "lab_manual":
            query = query.filter(func.lower(func.trim(Note.resource_type)).like("%lab%"))
        if sort_by == "upvotes":
            query = query.order_by(
                Note.is_teacher_verified.desc(),
                Note.is_pinned.desc(),
                Note.upvotes.desc(),
                Note.created_at.desc(),
            )
        else:
            query = query.order_by(
                Note.is_teacher_verified.desc(),
                Note.is_pinned.desc(),
                Note.created_at.desc(),
            )
        # CONTROLS: Stores the query value for the find notes workflow.
        query = query.options(load_only(
            Note.id,
            Note.title,
            Note.resource_type,
            Note.uploader_role,
            Note.upvotes,
            Note.subject_code,
            Note.branch,
            Note.semester,
            Note.user_id,
            Note.is_teacher_verified,
            Note.is_pinned,
        ), selectinload(Note.uploader).load_only(User.id, User.full_name))
        if uploader_note_ids is not None:
            notes = query.all()
        elif isinstance(query, Query):
            cache_key = (
                selected_branch,
                tuple(sorted(catalog_ids)),
                show_all_branches,
                selected_semester,
                selected_module,
                selected_resource,
                selected_subject_code,
                selected_note_type,
                sort_by,
            )
            note_ids, loaded_notes = _cached_public_note_ids(
                cache_key,
                lambda: query.all(),
            )
            if loaded_notes is not None:
                notes = loaded_notes
            elif note_ids:
                cached_notes = (
                    Note.query.filter(Note.id.in_(note_ids))
                    .options(load_only(
                        Note.id,
                        Note.title,
                        Note.resource_type,
                        Note.uploader_role,
                        Note.upvotes,
                        Note.subject_code,
                        Note.branch,
                        Note.semester,
                        Note.user_id,
                        Note.is_teacher_verified,
                        Note.is_pinned,
                    ), selectinload(Note.uploader).load_only(User.id, User.full_name))
                    .all()
                )
                notes_by_id = {note.id: note for note in cached_notes}
                notes = [notes_by_id[note_id] for note_id in note_ids if note_id in notes_by_id]
            else:
                notes = []
        else:
            notes = query.all()
    except Exception:
        app.logger.exception("Could not load notes for Find Notes")
        db.session.rollback()
        # CONTROLS: Stores the notes value for the find notes workflow.
        notes = []

    local_note_ids = {note.id for note in notes}
    uploader_ids = set(uploader_note_ids or ())
    for record in catalog_records:
        note = _note_from_catalog_record(record)
        if not note or note.id in local_note_ids:
            continue
        if uploader_note_ids is not None and note.id not in uploader_ids:
            continue
        if selected_branch and note_branch_code(note.branch) != note_branch_code(selected_branch):
            continue
        if selected_semester and semester_label(note.semester) != selected_semester:
            continue
        if selected_module and note.module_number != selected_module:
            continue
        if selected_resource and normalize_resource_type(note.resource_type) != selected_resource:
            continue
        if selected_subject_code and note.subject_code.upper() not in matching_curriculum_subject_codes(
            selected_subject_code,
            subject_catalog,
            display_branch or None,
        ):
            continue
        resource_type = note.resource_type.strip().casefold()
        uploader_role = note.uploader_role.strip().casefold()
        if selected_note_type == "student_note" and (
            uploader_role != "student" or resource_type != "study notes"
        ):
            continue
        if selected_note_type == "faculty_note" and (
            uploader_role != "teacher" or resource_type != "study notes"
        ):
            continue
        if selected_note_type == "pyq" and "pyq" not in resource_type:
            continue
        if selected_note_type == "handwritten" and "handwritten" not in resource_type:
            continue
        if selected_note_type == "lab_manual" and "lab" not in resource_type:
            continue
        notes.append(note)
        local_note_ids.add(note.id)

    rating_summaries = note_rating_summaries(
        [note.id for note in notes],
        user,
    )

    # CONTROLS: Stores the my upvotes value for the find notes workflow.
    my_upvotes = set()
    if notes and user:
        try:
            # CONTROLS: Stores the my upvotes value for the find notes workflow.
            my_upvotes = {
                row.note_id
                for row in Upvote.query.filter(
                    Upvote.user_id == user.id,
                    Upvote.note_id.in_([note.id for note in notes]),
                ).all()
            }
        except Exception:
            app.logger.exception("Could not load the user's note votes")
            db.session.rollback()

    # CONTROLS: Stores the clear uploader url value for the find notes workflow.
    clear_uploader_url = url_for(
        "notes_catalog",
        branch=("all" if show_all_branches else selected_branch or None),
        semester=selected_semester or None,
        subject=selected_subject_code or None,
        note_type=selected_note_type or None,
        module_number=selected_module or None,
        resource_type=selected_resource or None,
        sort=sort_by or None,
    )
    reset_filters_url = url_for(
        "notes_catalog",
        uploader=uploader_filter or None,
        uploader_id=uploader_id_filter or None,
    )
    return render_template(
        "notes.html",
        notes=notes,
        my_upvotes=my_upvotes,
        branch_options=BRANCH_OPTIONS,
        semester_options=SEMESTER_OPTIONS,
        subject_catalog=subject_catalog,
        subject_choices=subject_choices,
        note_type_options=NOTE_TYPE_OPTIONS,
        resource_types=RESOURCE_TYPES,
        module_options=valid_modules,
        selected_branch=selected_branch,
        show_all_branches=show_all_branches,
        display_branch=display_branch,
        selected_semester=selected_semester,
        selected_subject_code=selected_subject_code,
        selected_note_type=selected_note_type,
        selected_module=selected_module,
        selected_resource=selected_resource,
        sort_by=sort_by,
        uploader_filter=uploader_filter,
        uploader_id_filter=uploader_id_filter,
        uploader_name=uploader_name,
        clear_uploader_url=clear_uploader_url,
        reset_filters_url=reset_filters_url,
        rating_summaries=rating_summaries,
        current_user=user,
    )


# CONTROLS: Flask endpoint /api/upload-url for the upload url feature.
@app.route("/api/upload-url", methods=["POST"])
@login_required
def upload_url():
    if not get_current_user():
        return jsonify({"error": "Please sign in to upload a document."}), 401
    # CONTROLS: Stores the payload value for the upload url workflow.
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid upload URL request."}), 400
    # CONTROLS: Stores the file name value for the upload url workflow.
    file_name = payload.get("file_name")
    # CONTROLS: Stores the document size in bytes for the upload url workflow.
    file_size = payload.get("file_size")
    if not isinstance(file_name, str):
        return jsonify({"error": "A filename is required."}), 400
    if type(file_size) is not int:
        return jsonify({"error": "Invalid uploaded document size."}), 400
    # CONTROLS: Stores the extension value for the upload url workflow.
    extension = os.path.splitext(secure_filename(file_name.strip()))[1].lower()
    if extension not in {".pdf", ".docx"}:
        return jsonify({"error": "Only PDF and DOCX documents can be uploaded."}), 400
    if file_size < 1:
        return jsonify({"error": "The uploaded document size is invalid."}), 400
    if file_size > MAX_FILE_SIZE_BYTES:
        return jsonify({"error": MAX_UPLOAD_SIZE_ERROR_MESSAGE}), 400
    try:
        # CONTROLS: Stores the upload details value for the upload url workflow.
        upload_details = create_note_upload_url(file_name, file_size)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        app.logger.exception("Could not create a Supabase signed upload URL")
        return jsonify({"error": str(error)}), 502
    # CONTROLS: Stores the response value for the upload url workflow.
    response = jsonify(upload_details)
    # CONTROLS: Stores the cache control value for the upload url workflow.
    response.headers["Cache-Control"] = "no-store"
    return response


# CONTROLS: Flask endpoint /upload for the upload note feature.
@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload_note():
    """Validate a Supabase document and save its metadata and extracted text."""
    try:
        # CONTROLS: Stores the current user value for the upload note workflow.
        current_user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Upload")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    if not current_user:
        session.clear()
        return redirect(url_for("login"))

    # CONTROLS: Stores the request data value for the upload note workflow.
    request_data = None
    # CONTROLS: Stores the requested id value for the upload note workflow.
    requested_id = request.args.get("request_id", type=int)
    shared_request_id = request.args.get("shared_request_id", type=int)
    if requested_id:
        # CONTROLS: Stores the request data value for the upload note workflow.
        request_data = db.session.get(NoteRequest, requested_id)
        if not request_data or request_data.status != "open":
            flash("That note request is no longer open.", "error")
            return redirect(url_for("note_requests"))
    elif shared_request_id:
        try:
            shared_request = get_shared_note_request(shared_request_id)
        except Exception:
            app.logger.exception("Could not load shared note request %s", shared_request_id)
            flash("That note request could not be loaded. Please try again.", "error")
            return redirect(url_for("note_requests"))
        if not shared_request:
            flash("That note request is no longer open.", "error")
            return redirect(url_for("note_requests"))
        request_data = SimpleNamespace(
            **shared_request,
            shared_request_id=shared_request_id,
        )

    # CONTROLS: Stores the available branch and subject choices for the upload note workflow.
    subject_catalog = curriculum_subject_catalog()

    # CONTROLS: Handles render upload form for the current NoteVault workflow.
    def render_upload_form():
        return render_template(
            "upload.html",
            user=current_user,
            branch_options=BRANCH_OPTIONS,
            semester_options=SEMESTER_OPTIONS,
            resource_types=RESOURCE_TYPES,
            subject_catalog=subject_catalog,
            request_data=request_data,
        )

    if request.method == "POST":
        # CONTROLS: Stores the retry after value for the upload note workflow.
        retry_after = consume_rate_limit("upload", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many uploads. Please wait a minute and try again.", "error")
            return render_upload_form(), 429, {
                "Retry-After": str(retry_after)
            }

        uploaded_file = request.files.get("file")
        if uploaded_file and uploaded_file.filename:
            uploaded_file.stream.seek(0, os.SEEK_END)
            uploaded_file_size = uploaded_file.stream.tell()
            uploaded_file.stream.seek(0)
            if uploaded_file_size > MAX_FILE_SIZE_BYTES:
                flash(MAX_UPLOAD_SIZE_ERROR_MESSAGE, "error")
                return redirect(url_for("upload_note"))

        # CONTROLS: Stores the title value for the upload note workflow.
        title = request.form.get("title", "").strip()
        # CONTROLS: Stores the description value for the upload note workflow.
        description = request.form.get("description", "").strip()
        # CONTROLS: Stores the selected academic branch code for the upload note workflow.
        branch_code = normalize_branch(request.form.get("branch"))
        # CONTROLS: Stores the semester value value for the upload note workflow.
        semester_value = semester_label(request.form.get("semester"))
        # CONTROLS: Stores the semester number value for the upload note workflow.
        semester_number = parse_semester_number(semester_value)
        # CONTROLS: Stores the subject code value for the upload note workflow.
        subject_code = request.form.get("subject_code", "").strip().upper()
        # CONTROLS: Stores the module value value for the upload note workflow.
        module_value = request.form.get("module_number", "").strip()
        # CONTROLS: Stores the resource type value for the upload note workflow.
        resource_type = normalize_resource_type(request.form.get("resource_type", "Study Notes"))
        # CONTROLS: Stores the exam year value for the upload note workflow.
        exam_year = request.form.get("exam_year", "").strip()
        # CONTROLS: Stores the requested id value for the upload note workflow.
        requested_id = request.form.get("request_id", type=int)
        shared_request_id = request.form.get("shared_request_id", type=int)
        if requested_id:
            # CONTROLS: Stores the request data value for the upload note workflow.
            request_data = db.session.get(NoteRequest, requested_id)
        elif shared_request_id:
            try:
                shared_request = get_shared_note_request(shared_request_id)
            except Exception:
                app.logger.exception(
                    "Could not reload shared note request %s",
                    shared_request_id,
                )
                flash("That note request could not be loaded. Please try again.", "error")
                return redirect(url_for("note_requests"))
            request_data = (
                SimpleNamespace(
                    **shared_request,
                    shared_request_id=shared_request_id,
                )
                if shared_request else None
            )


        if not all([title, branch_code, semester_value, resource_type]):
            flash("Please fill in all required academic selection fields.", "error")
            return render_upload_form()

        if len(title) > 200:
            flash("Note title must be 200 characters or fewer.", "error")
            return render_upload_form()

        # CONTROLS: Stores the allowed subject codes value for the upload note workflow.
        allowed_subject_codes = {
            subject["code"]
            for subject in subject_choices_for(subject_catalog, branch_code, semester_value)
        }
        if subject_code not in allowed_subject_codes:
            flash("Select a subject from the chosen branch and semester.", "error")
            return render_upload_form()

        # CONTROLS: Stores the selected subject data value for the upload note workflow.
        selected_subject_data = next(
            (
                subject
                for subject in subject_choices_for(
                    subject_catalog, branch_code, semester_value
                )
                if subject["code"] == subject_code
            ),
            None,
        )
        # CONTROLS: Stores the allowed modules value for the upload note workflow.
        allowed_modules = [
            f"Module {module['number']}"
            for module in (selected_subject_data or {}).get("modules", [])
        ] + ["Full Syllabus"]
        if module_value not in allowed_modules:
            flash("Select a valid module.", "error")
            return render_upload_form()

        if resource_type != "PYQ Paper":
            # CONTROLS: Stores the exam year value for the upload note workflow.
            exam_year = None
        elif exam_year and exam_year not in {"2026", "2025", "2024", "2023", "2022"}:
            flash("Select a valid exam year.", "error")
            return render_upload_form()

        # CONTROLS: Stores the curriculum branch value for the upload note workflow.
        curriculum_branch = curriculum_branch_code(branch_code)
        # CONTROLS: Stores the subject value for the upload note workflow.
        subject = None
        if semester_number:
            for candidate in Subject.query.filter_by(
                branch_code=curriculum_branch, semester=semester_number
            ).all():
                if base_subject_code(candidate.code, candidate.branch_code) == subject_code:
                    # CONTROLS: Stores the subject value for the upload note workflow.
                    subject = candidate
                    break
        if not subject:
            flash("The selected subject is unavailable in the curriculum.", "error")
            return render_upload_form()


        # CONTROLS: Stores the module value for the upload note workflow.
        module = None
        # CONTROLS: Stores the module match value for the upload note workflow.
        module_match = re.fullmatch(r"Module ([1-5])", module_value)
        if subject and module_match:
            # CONTROLS: Stores the module value for the upload note workflow.
            module = Module.query.filter_by(
                subject_id=subject.id,
                module_number=int(module_match.group(1)),
            ).first()
            if not module:
                flash("The selected module is unavailable in the curriculum.", "error")
                return render_upload_form()


        if requested_id or shared_request_id:
            if not request_data or request_data.status != "open":
                flash("That note request is no longer open.", "error")
                return redirect(url_for("note_requests"))
            if (
                request_data.subject_code.upper() != subject_code
                or request_data.module_number != module_value
                or request_data.branch != branch_code
                or request_data.semester != semester_value
            ):
                flash("The uploaded note metadata must match the open request.", "error")
                return redirect(url_for("upload_note", request_id=requested_id))


        # CONTROLS: Stores the document location in Supabase Storage for the upload note workflow.
        storage_path = normalize_storage_path(request.form.get("storage_path", ""))
        if not re.fullmatch(r"notes/[0-9a-f]{32}\.(?:pdf|docx)", storage_path):
            flash("Upload the PDF or DOCX document before saving its details.", "error")
            return render_upload_form(), 400
        if Note.query.filter_by(file_path=storage_path).first():
            flash("That uploaded document has already been saved.", "error")
            return render_upload_form(), 409

        # CONTROLS: Stores the object path value for the upload note workflow.
        object_path = storage_path
        # CONTROLS: Stores the remote record inserted value for the upload note workflow.
        remote_record_inserted = False
        try:
            storage_path = verify_note_upload(storage_path)
            # CONTROLS: Stores the metadata value for the upload note workflow.
            metadata = extract_document_text(
                storage_path,
                os.path.basename(storage_path),
            )
            # CONTROLS: Stores the cached content value for the upload note workflow.
            cached_content = find_cached_content(metadata["file_hash"])
            # CONTROLS: Stores the file url value for the upload note workflow.
            file_url = create_pdf_url(storage_path)
        except Exception as error:
            app.logger.exception("Could not read uploaded document from Supabase")
            try:
                delete_pdf(storage_path)
            except Exception:
                app.logger.exception("Could not remove an invalid Supabase upload")
            if (
                isinstance(error, ValueError)
                and str(error) == MAX_UPLOAD_SIZE_ERROR_MESSAGE
            ):
                flash(MAX_UPLOAD_SIZE_ERROR_MESSAGE, "error")
                return redirect(url_for("upload_note"))
            flash(
                "Could not verify the document in Supabase Storage: "
                f"{storage_error_reason(error)}. Please upload it again.",
                "error",
            )
            return render_upload_form(), 400

        # CONTROLS: Stores the safe original value for the upload note workflow.
        safe_original = metadata["original_filename"]
        uploader_role = (
            "teacher" if _is_approved_teacher(current_user) else "student"
        )
        try:
            # CONTROLS: Stores the note value for the upload note workflow.
            note = Note(
                title=title,
                description=description,
                module_id=module.id if module else None,
                user_id=current_user.id,
                uploader_role=uploader_role,
                semester=semester_value,
                branch=branch_code,
                subject_code=subject_code,
                module_number=module_value,
                resource_type=resource_type,
                exam_year=exam_year,
                file_path=object_path,
                file_url=file_url,
                original_filename=safe_original,
                content_type=metadata["content_type"],
                file_size=metadata["file_size"],
                file_hash=metadata["file_hash"],
                page_count=metadata["page_count"],
                is_verified=True,
                is_teacher_verified=(uploader_role == "teacher"),
                is_pinned=False,
            )

            db.session.add(note)
            db.session.flush()
            insert_note_record(
                note,
                current_user,
                metadata["extracted_text"],
                cached_content,
            )
            # CONTROLS: Stores the remote record inserted value for the upload note workflow.
            remote_record_inserted = True
            local_matches = NoteRequest.query.filter_by(
                status="open",
                subject_code=subject_code,
                module_number=module_value,
                branch=branch_code,
                semester=semester_value,
            ).all()
            for matched_request in local_matches:
                matched_request.status = "fulfilled"
                matched_request.fulfilled_note_id = note.id
            db.session.commit()
            log_user_activity(current_user, "upload_note", note.title)
            log_note_activity("UPLOADED", note, current_user)

            try:
                fulfill_matching_note_requests(
                    note,
                    url_for("view_note", note_id=note.id),
                )
            except Exception:
                app.logger.exception(
                    "Note %s was uploaded, but matching requests could not be fulfilled",
                    note.id,
                )
                flash(
                    "The document uploaded, but request notifications could not be sent.",
                    "warning",
                )
            flash("Document uploaded successfully!", "success")
            return redirect(url_for("view_note", note_id=note.id))
        except Exception as error:
            print(f"Upload processing error: {error}", flush=True)
            traceback.print_exc()
            db.session.rollback()
            if remote_record_inserted:
                try:
                    remove_note_record(note.id)
                except Exception:
                    app.logger.exception("Could not remove a failed Supabase note record")
            if object_path:
                try:
                    delete_pdf(object_path)
                except Exception:
                    app.logger.exception("Could not remove a failed Supabase upload")
            error_message = storage_error_reason(error, max_length=None)
            if request.accept_mimetypes.accept_json:
                return jsonify({"error": error_message}), 500
            flash(
                "Could not save the document. Its uploaded file was removed; please try again.",
                "error",
            )

    return render_upload_form()



# CONTROLS: Flask endpoint /notes/<int:note_id>/delete for the delete note feature.
@app.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    # CONTROLS: Stores the current user value for the delete note workflow.
    current_user = get_current_user()
    if not current_user:
        session.clear()
        return redirect(url_for("login"))

    # CONTROLS: Stores the note value for the delete note workflow.
    note = db.get_or_404(Note, note_id)
    current_role = (
        current_user.get("role", "student") if isinstance(current_user, dict)
        else getattr(current_user, "role", "student")
    )
    is_teacher_moderation = (
        current_role == "teacher"
        and note.uploader_role == "student"
        and teacher_can_moderate_note(current_user, note)
    )
    current_user_id = (
        current_user.get("id") if isinstance(current_user, dict)
        else current_user.id
    )
    if note.user_id != current_user_id and not is_teacher_moderation:
        flash("You can only delete your own notes.", "error")
        return redirect(url_for("dashboard"))

    # CONTROLS: Stores the remote deactivated value for the delete note workflow.
    remote_deactivated = False
    # CONTROLS: Stores the document location in Supabase Storage for the delete note workflow.
    storage_path = note.file_path
    try:
        set_note_active(note.id, False)
        # CONTROLS: Stores the remote deactivated value for the delete note workflow.
        remote_deactivated = True
        log_note_activity(
            "TEACHER_MODERATED_DELETE" if is_teacher_moderation else "DELETED",
            note,
            current_user,
        )
        for request_data in note.requests_fulfilled:
            # CONTROLS: Stores the fulfilled note id value for the delete note workflow.
            request_data.fulfilled_note_id = None
        db.session.delete(note)
        db.session.commit()
        log_user_activity(current_user, "delete_note", getattr(note, "title", ""))
    except Exception:
        db.session.rollback()
        if remote_deactivated:
            try:
                set_note_active(note.id, True)
            except Exception:
                app.logger.exception("Could not restore the Supabase note after delete failure")
        app.logger.exception("Could not remove note %s from NoteVault", note.id)
        flash("Could not remove this note. Please try again.", "error")
        return redirect(url_for("dashboard"))


    try:
        delete_pdf(storage_path)
    except Exception:
        app.logger.exception("Could not remove note file %s from Supabase Storage", note_id)
        flash("The note was deleted, but its stored file could not be removed.", "error")
        return redirect(url_for("dashboard"))
    flash(
        "Note removed successfully." if is_teacher_moderation
        else "Note and stored file deleted successfully.",
        "success",
    )
    return redirect(url_for("notes_catalog") if is_teacher_moderation else url_for("dashboard"))


def teacher_can_moderate_note(user, note):
    user_branch = note_branch_code(
        (user.get("branch_code") or user.get("branch")) if isinstance(user, dict)
        else (getattr(user, "branch_code", None) or getattr(user, "branch", None))
    )
    return bool(
        _is_approved_teacher(user)
        and user_branch
        and user_branch == note_branch_code(note.branch)
    )


@app.route("/notes/<int:note_id>/moderate", methods=["POST"])
@login_required
def moderate_note(note_id):
    teacher = get_current_user()
    note = db.session.get(Note, note_id)
    if not teacher or not note or note.uploader_role != "student":
        abort(404)
    if not teacher_can_moderate_note(teacher, note):
        abort(403)

    action = request.form.get("action", "")
    if action == "verify":
        note.is_teacher_verified = True
        activity = "TEACHER_VERIFIED"
    elif action == "unverify":
        note.is_teacher_verified = False
        activity = "TEACHER_UNVERIFIED"
    elif action == "pin":
        note.is_pinned = True
        activity = "TEACHER_PINNED"
    elif action == "unpin":
        note.is_pinned = False
        activity = "TEACHER_UNPINNED"
    else:
        flash("Choose a valid note moderation action.", "error")
        return redirect(url_for("notes_catalog"))

    try:
        db.session.commit()
        log_note_activity(activity, note, teacher)
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not moderate note %s", note_id)
        flash("Could not update this note. Please try again.", "error")
        return redirect(url_for("notes_catalog"))
    flash("Note moderation updated.", "success")
    return redirect(url_for("notes_catalog"))


# ==================================================
# 7. VIEWER, DOWNLOAD & RATINGS ROUTES
# ==================================================

# CONTROLS: Saves the current user's Supabase-backed rating for a verified note.
@app.route("/api/notes/<int:note_id>/rate", methods=["POST"])
@login_required
def api_rate_note(note_id):
    note = _get_note_for_request(note_id)
    if not note or not note.is_verified:
        return jsonify({"success": False, "error": "Note not found."}), 404

    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    if _user_owns_note(note, user):
        return jsonify({
            "success": False,
            "error": "You cannot rate your own uploaded notes.",
        }), 400

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"success": False, "error": "A JSON rating is required."}), 400
    rating = payload.get("rating")
    if type(rating) is not int or not 1 <= rating <= 5:
        return jsonify({
            "success": False,
            "error": "Rating must be a whole number between 1 and 5.",
        }), 400
    review_text = payload.get("review_text", "")
    if not isinstance(review_text, str) or len(review_text) > 2000:
        return jsonify({
            "success": False,
            "error": "Review comments must be 2,000 characters or fewer.",
        }), 400

    user_id = note_rating_user_id(user)
    if not user_id:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    user_email = (
        user.get("email") if isinstance(user, dict)
        else getattr(user, "email", "")
    )
    reviewer_name = (
        user.get("full_name") if isinstance(user, dict)
        else getattr(user, "full_name", "")
    )
    try:
        summary = save_note_rating(
            note.id,
            user_id,
            user_email,
            rating,
            review_text=review_text,
            reviewer_name=reviewer_name,
        )
    except Exception as exc:
        app.logger.exception(
            "Could not save Supabase rating for note %s (%s)",
            note.id,
            type(exc).__name__,
        )
        return jsonify({
            "success": False,
            "error": "Ratings are temporarily unavailable. Please try again later.",
        }), 503

    return jsonify({
        "success": True,
        "average_rating": summary["average_rating"],
        "rating_count": summary["rating_count"],
        "user_rating": summary["user_rating"],
        "user_score": summary["user_rating"],
        "rating_breakdown": summary.get(
            "rating_breakdown",
            {score: 0 for score in range(1, 6)},
        ),
    })


def _user_owns_note(note, user):
    note_user_id = getattr(note, "user_id", None)
    user_id = (
        user.get("id") if isinstance(user, dict)
        else getattr(user, "id", None)
    )
    if note_user_id is not None and user_id is not None:
        if str(note_user_id) == str(user_id):
            return True
    note_email = str(
        getattr(note, "uploader_email", None)
        or getattr(note, "author_email", None)
        or ""
    ).strip().casefold()
    user_email = str(
        user.get("email", "") if isinstance(user, dict)
        else getattr(user, "email", "")
    ).strip().casefold()
    return bool(note_email and user_email and note_email == user_email)


@app.route("/notes/<int:note_id>/reviews", methods=["GET", "POST"])
@login_required
def note_reviews(note_id):
    note = _get_note_for_request(note_id)
    if not note:
        flash("That note could not be found.", "error")
        return redirect(url_for("find_notes"))
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))
    user_role = str(_user_value(user, "role") or "").strip().casefold()
    can_view_unverified = (
        _user_owns_note(note, user)
        or user_role in {"teacher", "admin"}
        or _is_admin_user(user)
    )
    if not note.is_verified and not can_view_unverified:
        abort(404)

    user_id = note_rating_user_id(user)
    if request.method == "POST":
        if _user_owns_note(note, user):
            flash("You cannot review your own uploaded notes.", "error")
            return redirect(url_for("note_reviews", note_id=note_id))
        try:
            rating = int(request.form.get("rating", ""))
        except (TypeError, ValueError):
            rating = 0
        review_text = request.form.get("review_text", "").strip()
        if not 1 <= rating <= 5:
            flash("Choose a star rating before submitting your review.", "error")
            return redirect(url_for("note_reviews", note_id=note_id))
        if len(review_text) > 2000:
            flash("Review comments must be 2,000 characters or fewer.", "error")
            return redirect(url_for("note_reviews", note_id=note_id))
        user_email = (
            user.get("email", "") if isinstance(user, dict)
            else getattr(user, "email", "")
        )
        reviewer_name = (
            user.get("full_name", "") if isinstance(user, dict)
            else getattr(user, "full_name", "")
        )
        try:
            save_note_rating(
                note.id,
                user_id,
                user_email,
                rating,
                review_text=review_text,
                reviewer_name=reviewer_name,
            )
        except Exception:
            app.logger.exception("Could not save review for note %s", note_id)
            flash("Reviews are temporarily unavailable. Please try again.", "error")
            return redirect(url_for("note_reviews", note_id=note_id))
        flash("Your review was submitted.", "success")
        return redirect(url_for("note_reviews", note_id=note_id))

    rating_summary = get_note_rating_summaries([note.id], user_id).get(
        int(note.id),
        {
            "average_rating": 0,
            "rating_count": 0,
            "user_rating": 0,
            "rating_breakdown": {score: 0 for score in range(1, 6)},
        },
    )
    reviews = get_note_reviews(note.id)
    try:
        reviewer_verification = get_verified_profiles(
            review.get("user_id") for review in reviews
        )
    except Exception:
        app.logger.exception("Could not load note reviewer verification badges")
        reviewer_verification = {}
    for review in reviews:
        review["reviewer_verified"] = bool(
            reviewer_verification.get(str(review.get("user_id") or ""))
        )
    return render_template(
        "note_reviews.html",
        note=note,
        reviews=reviews,
        rating_summary=rating_summary,
        can_review=not _user_owns_note(note, user),
        current_user=user,
    )


@app.route("/api/notifications", methods=["GET"])
@login_required
def api_notifications():
    user = get_current_user()
    user_id = note_rating_user_id(user) if user else ""
    if not user_id:
        return jsonify({"error": "Authentication required."}), 401
    try:
        notifications, unread_count = list_user_notifications(user_id)
    except Exception:
        app.logger.exception("Could not load notifications for the current user")
        return jsonify({"error": "Notifications are temporarily unavailable."}), 503

    safe_notifications = []
    for notification in notifications:
        link_url = str(notification.get("link_url") or "")
        if not link_url.startswith("/notes/") or link_url.startswith("//"):
            app.logger.warning("Skipped a notification with an invalid destination.")
            continue
        safe_notifications.append({
            "id": notification.get("id"),
            "title": notification.get("title"),
            "message": notification.get("message"),
            "link_url": link_url,
            "is_read": bool(notification.get("is_read")),
            "created_at": notification.get("created_at"),
        })
    return jsonify({
        "notifications": safe_notifications,
        "unread_count": unread_count,
    })


@app.route("/api/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def api_mark_notification_read(notification_id):
    user = get_current_user()
    user_id = note_rating_user_id(user) if user else ""
    if not user_id:
        return jsonify({"error": "Authentication required."}), 401
    try:
        marked = mark_notification_read(notification_id, user_id)
    except Exception:
        app.logger.exception(
            "Could not mark notification %s as read",
            notification_id,
        )
        return jsonify({"error": "Could not update this notification."}), 503
    if not marked:
        return jsonify({"error": "Notification not found."}), 404
    return jsonify({"success": True})


# CONTROLS: Flask endpoint /notes/view/<int:note_id>, /notes/<int:note_id>/view for the view note feature.
@app.route("/notes/view/<int:note_id>")
@app.route("/notes/<int:note_id>/view")
@login_required
def view_note(note_id):
    """Split-screen PDF reader and the current user's private revision scratchpad."""
    # CONTROLS: Stores the note value for the view note workflow.
    note = _get_note_for_request(note_id)
    # CONTROLS: Stores the user value for the view note workflow.
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    is_remote_note = getattr(note, "is_remote_catalog_record", False)
    user_role = (
        user.get("role", "student") if isinstance(user, dict)
        else getattr(user, "role", "student")
    )
    if user_role == "student" and hasattr(note, "views") and not is_remote_note:
        try:
            note.views = (note.views or 0) + 1
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not record student view for note %s", note_id)

    # CONTROLS: Stores the existing rating value for the view note workflow.
    existing_rating = Rating.query.filter_by(note_id=note.id, user_id=user.id).first()
    rating_summary = note_rating_summaries([note.id], user).get(note.id, {})
    # CONTROLS: Stores the scratchpad value for the view note workflow.
    scratchpad = PersonalNote.query.filter_by(user_id=user.id, note_id=note.id).first()
    # CONTROLS: Stores the has upvoted value for the view note workflow.
    has_upvoted = Upvote.query.filter_by(user_id=user.id, note_id=note.id).first() is not None
    try:
        # CONTROLS: Stores the pdf url value for the view note workflow.
        pdf_url = resolve_note_pdf_url(note)
    except Exception:
        app.logger.exception("Could not create a document URL for note %s", note.id)
        flash("The document could not be opened from storage. Please try again later.", "error")
        # CONTROLS: Stores the pdf url value for the view note workflow.
        pdf_url = ""


    return render_template(
        "note_detail.html",
        note=note,
        user_rating=existing_rating.score if existing_rating else 0,
        rating_summary=rating_summary,
        current_user=user,
        my_upvotes={note.id} if has_upvoted else set(),
        scratchpad_content=scratchpad.content if scratchpad else "",
        pdf_url=pdf_url,
    )



# CONTROLS: Flask endpoint /notes/preview/<int:note_id> for the preview note pdf feature.
@app.route("/notes/preview/<int:note_id>")
@login_required
def preview_note_pdf(note_id):
    """Redirect to a short-lived URL for the private Supabase document."""
    # CONTROLS: Stores the note value for the preview note pdf workflow.
    note = _get_note_for_request(note_id)
    # CONTROLS: Stores the user value for the preview note pdf workflow.
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    if not note.file_path.startswith("notes/"):
        abort(404)
    try:
        return redirect(resolve_note_pdf_url(note))
    except Exception:
        app.logger.exception("Could not create a preview URL for note %s", note.id)
        abort(503)


# CONTROLS: Flask endpoint /notes/download/<int:note_id> for the download note feature.
@app.route("/notes/download/<int:note_id>")
@login_required
def download_note(note_id):
    """Count and download a stored document."""
    # CONTROLS: Stores the note value for the download note workflow.
    note = _get_note_for_request(note_id)
    # CONTROLS: Stores the user value for the download note workflow.
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)


    if not note.file_path.startswith("notes/"):
        abort(404)
    try:
        # CONTROLS: Stores the file content value for the download note workflow.
        file_content = download_pdf(note.file_path)
    except Exception:
        app.logger.exception("Could not download note %s from Supabase Storage", note.id)
        abort(502)


    is_remote_note = getattr(note, "is_remote_catalog_record", False)
    # CONTROLS: Updates the downloads value for the download note workflow.
    note.downloads += 1
    user_role = (
        user.get("role", "student") if isinstance(user, dict)
        else getattr(user, "role", "student")
    )
    if user_role == "student" and hasattr(note, "student_downloads") and not is_remote_note:
        note.student_downloads = (note.student_downloads or 0) + 1
    if not is_remote_note:
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not count a note download")
            abort(500)

    return send_file(
        BytesIO(file_content),
        mimetype=note.content_type,
        as_attachment=True,
        download_name=note.original_filename,
    )


# CONTROLS: Flask endpoint /notes/<int:note_id>/upvote for the upvote note feature.
@app.route("/notes/<int:note_id>/upvote", methods=["POST"])
@login_required
def upvote_note(note_id):
    # CONTROLS: Stores the note value for the upvote note workflow.
    note = db.session.get(Note, note_id)
    # CONTROLS: Stores the user value for the upvote note workflow.
    user = get_current_user()
    if not note or not note.is_verified:
        return jsonify({"error": "Note not found."}), 404
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    # CONTROLS: Stores the upvote value for the upvote note workflow.
    upvote = Upvote.query.filter_by(user_id=user.id, note_id=note.id).first()
    if upvote:
        db.session.delete(upvote)
    else:
        db.session.add(Upvote(user_id=user.id, note_id=note.id))
    try:
        db.session.flush()
        # CONTROLS: Stores the upvotes value for the upvote note workflow.
        note.upvotes = Upvote.query.filter_by(note_id=note.id).count()
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "This upvote could not be applied. Refresh and try again."}), 409
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not update an upvote")
        return jsonify({"error": "Could not save your upvote."}), 500

    return jsonify({
        "upvoted": not bool(upvote),
        "upvotes": note.upvotes,
    })


# CONTROLS: Flask endpoint /notes/<int:note_id>/scratchpad for the save scratchpad feature.
@app.route("/notes/<int:note_id>/scratchpad", methods=["POST"])
@login_required
def save_scratchpad(note_id):
    # CONTROLS: Stores the note value for the save scratchpad workflow.
    note = db.session.get(Note, note_id)
    # CONTROLS: Stores the user value for the save scratchpad workflow.
    user = get_current_user()
    if not note or not note.is_verified:
        return jsonify({"error": "Note not found."}), 404
    if not user:
        return jsonify({"error": "Authentication required."}), 401


    # CONTROLS: Stores the payload value for the save scratchpad workflow.
    payload = request.get_json(silent=True) or request.form
    # CONTROLS: Stores the content value for the save scratchpad workflow.
    content = str(payload.get("content", ""))
    if len(content) > 50000:
        return jsonify({"error": "Scratchpad notes must be 50,000 characters or fewer."}), 400

    # CONTROLS: Stores the personal note value for the save scratchpad workflow.
    personal_note = PersonalNote.query.filter_by(user_id=user.id, note_id=note.id).first()
    if personal_note:
        # CONTROLS: Stores the content value for the save scratchpad workflow.
        personal_note.content = content
    else:
        # CONTROLS: Stores the personal note value for the save scratchpad workflow.
        personal_note = PersonalNote(user_id=user.id, note_id=note.id, content=content)
        db.session.add(personal_note)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save a personal scratchpad")
        return jsonify({"error": "Could not save your revision notes."}), 500
    return jsonify({"success": True, "saved_at": personal_note.updated_at.isoformat()})


# CONTROLS: Loads ai note for the current NoteVault workflow.
def load_ai_note(note_id, require_text=True, allow_missing=False):
    # CONTROLS: Stores the note value for the load ai note workflow.
    note = _get_note_for_request(note_id)
    # CONTROLS: Stores the user value for the load ai note workflow.
    user = get_current_user()
    if not note and allow_missing:
        return None, None, None
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        return None, None, (jsonify({"error": "Note not found."}), 404)

    is_pdf = any(
        str(value or "").lower().endswith(".pdf")
        for value in (note.original_filename, note.file_path)
    )
    empty_text_message = (
        "This PDF appears to be scanned/image-based and cannot be summarized "
        "automatically yet."
        if is_pdf
        else "This document has no extractable text."
    )

    try:
        # CONTROLS: Stores the record value for the load ai note workflow.
        record = get_note_record(note.id)
    except Exception:
        app.logger.warning(
            "Optional AI cache read failed for note %s; loading its source file.",
            note.id,
            exc_info=True,
        )
        record = None

    cached_record = record if isinstance(record, dict) else {}
    if not require_text:
        cached_record.setdefault("file_hash", note.file_hash)
        cached_record.setdefault("extracted_text", "")
        return note, cached_record, None

    if not str(cached_record.get("extracted_text") or "").strip():
        try:
            metadata = extract_document_text(
                note.file_path,
                note.original_filename,
            )
        except Exception:
            app.logger.exception("Could not load source file for AI note %s", note.id)
            return None, None, (
                jsonify({
                    "error": "Could not retrieve this document for AI study tools. "
                    "Please try again later."
                }),
                503,
            )
        extracted_text = str(metadata.get("extracted_text") or "").strip()
        if not extracted_text:
            return None, None, (
                jsonify({"error": empty_text_message}),
                422,
            )
        cached_record = {
            **cached_record,
            "file_hash": (
                cached_record.get("file_hash")
                or metadata.get("file_hash")
                or note.file_hash
            ),
            "extracted_text": extracted_text,
        }
    if not str(cached_record.get("extracted_text") or "").strip():
        return None, None, (
            jsonify({"error": empty_text_message}),
            422,
        )
    cached_record.setdefault("file_hash", note.file_hash)
    return note, cached_record, None


def _cached_flashcards(value, note_id):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            app.logger.warning(
                "Stored flashcards for note %s are invalid JSON; regenerating.",
                note_id,
            )
            return None
    if isinstance(value, dict):
        value = value.get("flashcards")
    if (
        not isinstance(value, list)
        or not value
        or any(
            not isinstance(card, dict)
            or not isinstance(card.get("question") or card.get("front"), str)
            or not (card.get("question") or card.get("front")).strip()
            or not isinstance(card.get("answer") or card.get("back"), str)
            or not (card.get("answer") or card.get("back")).strip()
            for card in value
        )
    ):
        app.logger.warning(
            "Stored flashcards for note %s have an invalid shape; regenerating.",
            note_id,
        )
        return None
    return [
        {
            "question": (card.get("question") or card.get("front")).strip(),
            "answer": (card.get("answer") or card.get("back")).strip(),
        }
        for card in value
    ]


def _note_ai_context(note, payload):
    payload = payload if isinstance(payload, dict) else {}
    client_context = payload.get("note_context")
    client_context = client_context if isinstance(client_context, dict) else {}
    module = getattr(note, "module", None) if note is not None else None
    subject = getattr(getattr(module, "subject", None), "name", None)
    module_title = getattr(module, "title", None)

    def field(*values):
        for value in values:
            if isinstance(value, (str, int, float)) and str(value).strip():
                return str(value).strip()[:2000]
        return ""

    def client_field(name):
        return client_context.get(name) or payload.get(name)

    return {
        "title": field(
            getattr(note, "title", None) if note is not None else None,
            client_field("title"),
        ),
        "subject": field(
            subject,
            getattr(note, "subject_code", None) if note is not None else None,
            client_field("subject"),
        ),
        "module": field(
            module_title,
            getattr(note, "module_number", None) if note is not None else None,
            client_field("module"),
        ),
        "description": field(
            getattr(note, "description", None) if note is not None else None,
            client_field("description"),
        ),
        "branch": field(
            getattr(note, "branch", None) if note is not None else None,
            client_field("branch"),
        ),
        "semester": field(
            getattr(note, "semester", None) if note is not None else None,
            client_field("semester"),
        ),
    }


def _ensure_note_ai_title(note_context):
    if note_context["title"]:
        return
    note_context["title"] = " / ".join(
        value for value in (note_context["subject"], note_context["module"]) if value
    ) or "Study Note"


def _cached_mind_map(value, note_id):
    if value is None:
        return None
    from services.ai_service import normalize_mind_map

    try:
        return normalize_mind_map(value)
    except ValueError:
        app.logger.warning(
            "Stored mind map for note %s has an invalid shape; regenerating.",
            note_id,
        )
        return None


# CONTROLS: Flask endpoint /api/notes/<int:note_id>/summary for note summaries.
@app.route("/api/notes/<int:note_id>/summary", methods=["POST"])
@login_required
def api_note_summary(note_id):
    from services.ai_service import (
        AIServiceUnavailable,
        generate_summary,
        is_structured_summary,
    )

    note, record, error_response = load_ai_note(note_id)
    if error_response:
        return error_response

    summary_text = record.get("summary_text")
    if is_structured_summary(summary_text):
        return jsonify({"summary": summary_text.strip(), "cached": True})
    if summary_text:
        app.logger.warning(
            "Stored summary for note %s has an invalid shape; regenerating.",
            note.id,
        )

    try:
        summary = generate_summary(record["extracted_text"])
        update_cached_content(record["file_hash"], "summary_text", summary)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except ValueError as exc:
        app.logger.warning(
            "AI provider returned an invalid summary for note %s: %s",
            note.id,
            str(exc)[:500],
        )
        return jsonify({
            "error": "Could not create a summary from this note. Please try again."
        }), 502
    except Exception:
        app.logger.exception("Could not generate or cache a summary for note %s", note.id)
        return jsonify({"error": "Could not generate or save the summary."}), 502
    return jsonify({"summary": summary, "cached": False})


# CONTROLS: Flask endpoint /api/notes/<int:note_id>/flashcards for the api note flashcards feature.
@app.route("/api/notes/<int:note_id>/flashcards", methods=["POST"])
@login_required
def api_note_flashcards(note_id):
    from services.ai_service import (
        AIServiceUnavailable,
        generate_flashcards,
        generate_flashcards_from_metadata,
    )

    note, record, error_response = load_ai_note(
        note_id,
        require_text=False,
        allow_missing=True,
    )
    if error_response:
        return error_response
    record = record or {}
    if record.get("flashcards_json"):
        # CONTROLS: Stores the flashcards value for the api note flashcards workflow.
        flashcards = _cached_flashcards(record["flashcards_json"], note.id)
        if flashcards is not None:
            return jsonify({"flashcards": flashcards, "cached": True})
    user = get_current_user()
    fallback_cards = find_fallback_flashcards(note_id, user.id)
    if fallback_cards:
        flashcards = _cached_flashcards(fallback_cards, note_id)
        if flashcards is not None:
            return jsonify({"flashcards": flashcards, "cached": True})

    extracted_text = str(record.get("extracted_text") or "").strip()
    if not extracted_text and note is not None:
        try:
            metadata = extract_document_text(
                note.file_path,
                note.original_filename,
            )
            extracted_text = str(metadata.get("extracted_text") or "").strip()
            record["file_hash"] = (
                record.get("file_hash")
                or metadata.get("file_hash")
                or note.file_hash
            )
        except Exception:
            app.logger.exception(
                "Could not retrieve source text for flashcards on note %s",
                note_id,
            )

    note_context = _note_ai_context(note, request.get_json(silent=True))
    _ensure_note_ai_title(note_context)
    try:
        if extracted_text:
            flashcards = generate_flashcards(extracted_text)
        else:
            flashcards = generate_flashcards_from_metadata(note_context)
        if record.get("file_hash"):
            update_cached_content(
                record["file_hash"],
                "flashcards_json",
                flashcards,
            )
        save_fallback_flashcards(note_id, user.id, flashcards)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except ValueError:
        app.logger.warning(
            "Could not build flashcards from note context for note %s",
            note_id,
        )
        return jsonify({"error": "Could not create flashcards for this note."}), 502
    except Exception:
        app.logger.exception("Could not generate or cache flashcards for note %s", note_id)
        return jsonify({"error": "Could not generate or save flashcards."}), 502
    return jsonify({"flashcards": flashcards, "cached": False})


# CONTROLS: Flask endpoint /api/notes/<int:note_id>/mind-map for note mind maps.
@app.route("/api/notes/<int:note_id>/mind-map", methods=["POST"])
@login_required
def api_note_mind_map(note_id):
    from services.ai_service import AIServiceUnavailable, generate_mind_map

    note, record, error_response = load_ai_note(note_id)
    if error_response:
        return error_response
    mind_map = _cached_mind_map(record.get("mind_map_json"), note.id)
    if mind_map is not None:
        return jsonify({"mind_map": mind_map, "cached": True})
    try:
        mind_map = generate_mind_map(record["extracted_text"])
        update_cached_content(record["file_hash"], "mind_map_json", mind_map)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except ValueError:
        app.logger.warning("AI provider returned an invalid mind map for note %s", note.id)
        return jsonify({
            "error": "Could not create a mind map from this note. Please try again."
        }), 502
    except Exception:
        app.logger.exception("Could not generate a mind map for note %s", note.id)
        return jsonify({
            "error": "Could not create a mind map right now. Please try again."
        }), 502
    return jsonify({"mind_map": mind_map, "cached": False})


# CONTROLS: Flask endpoint /api/notes/<int:note_id>/ask for the api note ask feature.
@app.route("/api/notes/<int:note_id>/ask", methods=["POST"])
@login_required
def api_note_ask(note_id):
    from services.ai_service import AIServiceUnavailable, answer_question

    # CONTROLS: Stores the payload value for the api note ask workflow.
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "A JSON request body is required."}), 400
    # CONTROLS: Stores the question value for the api note ask workflow.
    question = payload.get("question")
    # CONTROLS: Stores the history value for the api note ask workflow.
    history = payload.get("history", [])
    if not isinstance(question, str) or not question.strip():
        return jsonify({"error": "Enter a question about this document."}), 400
    if not isinstance(history, list) or any(
        not isinstance(message, dict)
        or message.get("role") not in {"user", "assistant"}
        or not isinstance(message.get("content"), str)
        for message in history
    ):
        return jsonify({"error": "Chat history must contain user and assistant messages."}), 400
    note, record, error_response = load_ai_note(
        note_id,
        require_text=False,
        allow_missing=True,
    )
    if error_response:
        return error_response

    record = record or {}
    extracted_text = str(record.get("extracted_text") or "").strip()
    pdf_bytes = None
    pdf_downloaded = False
    is_pdf = note is not None and (
        str(getattr(note, "content_type", "") or "").lower() == "application/pdf"
        or str(note.original_filename or "").lower().endswith(".pdf")
        or str(note.file_path or "").lower().endswith(".pdf")
    )
    if note is not None and not extracted_text:
        try:
            source = extract_document_text(
                note.file_path,
                note.original_filename,
                include_file_bytes=True,
            )
            extracted_text = str(source.get("extracted_text") or "").strip()
            candidate_pdf = source.get("file_bytes")
            if is_pdf and isinstance(candidate_pdf, bytes) and candidate_pdf:
                pdf_downloaded = True
                if not extracted_text:
                    pdf_bytes = candidate_pdf
        except Exception:
            app.logger.exception(
                "Could not retrieve source text for Ask AI on note %s",
                note_id,
            )
            if is_pdf:
                try:
                    pdf_bytes = download_pdf(note.file_path)
                    pdf_downloaded = bool(pdf_bytes)
                except Exception:
                    app.logger.exception(
                        "Could not download PDF bytes for Ask AI on note %s",
                        note_id,
                    )

    app.logger.info(
        "Ask AI note %s PDF downloaded=%s found=%s extracted_text_chars=%d",
        note_id,
        pdf_downloaded,
        bool(is_pdf and note.file_path),
        len(extracted_text),
    )

    note_context = _note_ai_context(note, payload)
    _ensure_note_ai_title(note_context)
    try:
        # CONTROLS: Stores the answer value for the api note ask workflow.
        answer_options = {"metadata": note_context}
        if pdf_bytes is not None:
            answer_options["pdf_bytes"] = pdf_bytes
        answer = answer_question(
            extracted_text,
            question,
            history,
            **answer_options,
        )
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("Could not answer a question about note %s", note_id)
        return jsonify({"error": "Could not answer that question right now."}), 502
    return jsonify({"answer": answer})


# CONTROLS: Flask endpoint /notes/rate/<int:note_id> for the rate note feature.
@app.route("/notes/rate/<int:note_id>", methods=["POST"])
@login_required
def rate_note(note_id):
    """Submit or update a 1-5 star rating for a note."""
    # CONTROLS: Stores the note value for the rate note workflow.
    note = _get_note_for_request(note_id)
    if not note or not note.is_verified:
        return jsonify({"success": False, "error": "Note not found."}), 404

    # CONTROLS: Stores the user value for the rate note workflow.
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    # CONTROLS: Stores the json body value for the rate note workflow.
    json_body = request.get_json(silent=True) or {}
    # CONTROLS: Stores the raw score value for the rate note workflow.
    raw_score = request.form.get("score") if "score" in request.form else json_body.get("score")

    if raw_score is None or str(raw_score).strip() == "":
        return jsonify({"success": False, "error": "Rating score is required."}), 400

    try:
        # CONTROLS: Stores the score value for the rate note workflow.
        score = int(raw_score)
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid score value."}), 400

    if not (1 <= score <= 5):
        return jsonify({"success": False, "error": "Score must be between 1 and 5."}), 400

    if _user_owns_note(note, user):
        return jsonify({"success": False, "error": "You cannot rate your own uploaded notes."}), 400

    if getattr(note, "is_remote_catalog_record", False):
        user_id = note_rating_user_id(user)
        if not user_id:
            return jsonify({"success": False, "error": "Authentication required."}), 401
        user_email = (
            user.get("email", "") if isinstance(user, dict)
            else getattr(user, "email", "")
        )
        reviewer_name = (
            user.get("full_name", "") if isinstance(user, dict)
            else getattr(user, "full_name", "")
        )
        try:
            summary = save_note_rating(
                note.id,
                user_id,
                user_email,
                score,
                reviewer_name=reviewer_name,
            )
        except Exception:
            app.logger.exception("Could not save rating for Supabase note %s", note.id)
            return jsonify({
                "success": False,
                "error": "Ratings are temporarily unavailable. Please try again later.",
            }), 503
        return jsonify({
            "success": True,
            "message": "Rating saved successfully!",
            "average_rating": summary["average_rating"],
            "rating_count": summary["rating_count"],
            "user_score": score,
        })

    # CONTROLS: Stores the rating value for the rate note workflow.
    rating = Rating.query.filter_by(note_id=note.id, user_id=user.id).first()
    if rating:
        # CONTROLS: Stores the score value for the rate note workflow.
        rating.score = score
    else:
        # CONTROLS: Stores the rating value for the rate note workflow.
        rating = Rating(note_id=note.id, user_id=user.id, score=score)
        db.session.add(rating)

    try:
        db.session.commit()
        return jsonify({
            "success": True,
            "message": "Rating saved successfully!",
            "average_rating": note.average_rating,
            "rating_count": note.rating_count,
            "user_score": score,
        })
    except Exception:
        db.session.rollback()
        return jsonify({"success": False, "error": "Failed to record rating."}), 500



# ==================================================
# 8. SYLLABUS EXPLORER & PROFILE ROUTES
# ==================================================

# CONTROLS: Flask endpoint /syllabus for the syllabus feature.
@app.route("/syllabus")
def syllabus():
    """Browse curriculum and track per-user module completion."""
    try:
        # CONTROLS: Stores the user value for the syllabus workflow.
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Syllabus")
        db.session.rollback()
        # CONTROLS: Stores the user value for the syllabus workflow.
        user = None

    # CONTROLS: Stores the selected academic branch for the syllabus workflow.
    selected_branch = normalize_branch(request.args.get("branch")) or ""
    # CONTROLS: Stores the selected semester number value for the syllabus workflow.
    selected_semester_number = (
        parse_semester_number(request.args.get("semester"))
        if selected_branch else None
    )
    # CONTROLS: Stores the selected academic semester for the syllabus workflow.
    selected_semester = (
        f"Sem {selected_semester_number}" if selected_semester_number else ""
    )
    # CONTROLS: Stores the available branch and subject choices for the syllabus workflow.
    subject_catalog = curriculum_subject_catalog()
    catalog_subjects = {}
    for branch_catalog in subject_catalog.values():
        for semester_subjects in branch_catalog.values():
            for catalog_subject in semester_subjects:
                catalog_subjects.setdefault(catalog_subject["code"], catalog_subject)
    total_subject_count = len(catalog_subjects)
    # CONTROLS: Stores the subject choices value for the syllabus workflow.
    subject_choices = (
        subject_choices_for(subject_catalog, selected_branch, selected_semester)
        if selected_branch and selected_semester else []
    )
    # CONTROLS: Stores the selected subject code value for the syllabus workflow.
    selected_subject_code = request.args.get("subject_code", "").strip().upper()
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        # CONTROLS: Stores the selected subject code value for the syllabus workflow.
        selected_subject_code = ""

    # CONTROLS: Stores the selection complete value for the syllabus workflow.
    selection_complete = bool(
        selected_branch and selected_semester_number and selected_subject_code
    )
    # CONTROLS: Stores the subjects value for the syllabus workflow.
    subjects = []
    # CONTROLS: Stores the modules by subject value for the syllabus workflow.
    modules_by_subject = {}
    # CONTROLS: Stores the syllabus details by subject value for the syllabus workflow.
    syllabus_details_by_subject = {}
    if selection_complete:
        try:
            # CONTROLS: Stores the subjects value for the syllabus workflow.
            subjects = Subject.query.filter_by(
                branch_code=curriculum_branch_code(selected_branch),
                semester=selected_semester_number,
            ).order_by(Subject.code).all()
            # CONTROLS: Stores the subjects value for the syllabus workflow.
            subjects = [
                subject for subject in subjects
                if base_subject_code(subject.code, subject.branch_code)
                == selected_subject_code
            ]
            for subject in subjects:
                # CONTROLS: Stores the stored value value for the syllabus workflow.
                modules_by_subject[subject.id] = subject.modules.all()
                # CONTROLS: Stores the stored value value for the syllabus workflow.
                syllabus_details_by_subject[subject.id] = subject.syllabus_detail
        except Exception:
            app.logger.exception("Could not load Syllabus subjects")
            db.session.rollback()
            # CONTROLS: Stores the subjects value for the syllabus workflow.
            subjects = []
            # CONTROLS: Stores the modules by subject value for the syllabus workflow.
            modules_by_subject = {}
            # CONTROLS: Stores the syllabus details by subject value for the syllabus workflow.
            syllabus_details_by_subject = {}

    # CONTROLS: Stores the subject code display value for the syllabus workflow.
    subject_code_display = {
        subject.id: base_subject_code(subject.code, subject.branch_code)
        for subject in subjects
    }
    # CONTROLS: Stores the completed modules value for the syllabus workflow.
    completed_modules = set()
    if user:
        try:
            # CONTROLS: Stores the progress rows value for the syllabus workflow.
            progress_rows = SyllabusProgress.query.filter_by(user_id=user.id).all()
            # CONTROLS: Stores the completed modules value for the syllabus workflow.
            completed_modules = {
                (row.subject_code, row.module_number)
                for row in progress_rows
                if row.completed
            }
        except Exception:
            app.logger.exception("Could not load Syllabus progress")
            db.session.rollback()
            # CONTROLS: Stores the completed modules value for the syllabus workflow.
            completed_modules = set()

    # CONTROLS: Stores the cacheable value for the syllabus workflow.
    cacheable = (
        not has_authenticated_session()
        and not session.get("_flashes")
        and not user
    )
    # CONTROLS: Stores the response value for the syllabus workflow.
    response = app.make_response(render_template(
        "syllabus.html",
        user=user,
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        selected_subject_code=selected_subject_code,
        selection_complete=selection_complete,
        semester_options=SEMESTER_OPTIONS,
        branch_options=BRANCH_OPTIONS,
        subject_catalog=subject_catalog,
        subject_choices=subject_choices,
        subjects=subjects,
        modules_by_subject=modules_by_subject,
        syllabus_details_by_subject=syllabus_details_by_subject,
        subject_code_display=subject_code_display,
        completed_modules=completed_modules,
        total_subject_count=total_subject_count,
    ))
    if cacheable:
        # CONTROLS: Stores the cache control value for the syllabus workflow.
        response.headers["Cache-Control"] = (
            "public, s-maxage=120, stale-while-revalidate=600"
        )
    else:
        # CONTROLS: Stores the cache control value for the syllabus workflow.
        response.headers["Cache-Control"] = "private, no-store"
    return response


# CONTROLS: Flask endpoint /syllabus/toggle for the toggle syllabus progress feature.
@app.route("/syllabus/toggle", methods=["POST"])
@login_required
def toggle_syllabus_progress():
    # CONTROLS: Stores the user value for the toggle syllabus progress workflow.
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    # CONTROLS: Stores the payload value for the toggle syllabus progress workflow.
    payload = request.get_json(silent=True) or request.form
    # CONTROLS: Stores the subject code value for the toggle syllabus progress workflow.
    subject_code = str(payload.get("subject_code", "")).strip().upper()
    # CONTROLS: Stores the module number value for the toggle syllabus progress workflow.
    module_number = str(payload.get("module_number", "")).strip()
    # CONTROLS: Stores the subject value for the toggle syllabus progress workflow.
    subject = Subject.query.filter_by(code=subject_code).first()
    # CONTROLS: Stores the match value for the toggle syllabus progress workflow.
    match = re.fullmatch(r"Module ([1-5])", module_number)
    if not subject or not match:
        return jsonify({"error": "Choose a valid syllabus subject and module."}), 400
    if not Module.query.filter_by(
        subject_id=subject.id, module_number=int(match.group(1))
    ).first():
        return jsonify({"error": "This module is not present in the selected syllabus."}), 400

    # CONTROLS: Stores the raw completed value for the toggle syllabus progress workflow.
    raw_completed = payload.get("completed")
    if isinstance(raw_completed, bool):
        # CONTROLS: Stores the completed value for the toggle syllabus progress workflow.
        completed = raw_completed
    elif raw_completed is None:
        # CONTROLS: Stores the completed value for the toggle syllabus progress workflow.
        completed = None
    else:
        # CONTROLS: Stores the completed value for the toggle syllabus progress workflow.
        completed = str(raw_completed).strip().lower() in ("1", "true", "yes", "on")

    # CONTROLS: Stores the progress value for the toggle syllabus progress workflow.
    progress = SyllabusProgress.query.filter_by(
        user_id=user.id,
        subject_code=subject.code,
        module_number=module_number,
    ).first()
    if progress is None:
        # CONTROLS: Stores the progress value for the toggle syllabus progress workflow.
        progress = SyllabusProgress(
            user_id=user.id,
            subject_code=subject.code,
            module_number=module_number,
            completed=bool(completed),
        )
        db.session.add(progress)
    else:
        # CONTROLS: Stores the completed value for the toggle syllabus progress workflow.
        progress.completed = not progress.completed if completed is None else completed


    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save syllabus progress")
        return jsonify({"error": "Could not save syllabus progress."}), 500
    return jsonify({"success": True, "completed": progress.completed})


# CONTROLS: Flask endpoint /requests for the note requests feature.
@app.route("/requests", methods=["GET", "POST"])
@login_required
def note_requests():
    # CONTROLS: Stores the user value for the note requests workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    # CONTROLS: Stores the available branch and subject choices for the note requests workflow.
    subject_catalog = curriculum_subject_catalog()
    # CONTROLS: Stores the user branch value for the note requests workflow.
    user_branch = "CV" if user.branch_code == "CE" else user.branch_code
    # CONTROLS: Stores the selected academic branch for the note requests workflow.
    selected_branch = (
        normalize_branch(request.args.get("branch"))
        or normalize_branch(user_branch)
        or BRANCH_OPTIONS[0]
    )
    # CONTROLS: Stores the selected academic semester for the note requests workflow.
    selected_semester = (
        semester_label(request.args.get("semester"))
        or semester_label(user.semester)
        or SEMESTER_OPTIONS[0]
    )
    # CONTROLS: Stores the selected subject code value for the note requests workflow.
    selected_subject_code = request.args.get("subject_code", "").strip().upper()
    # CONTROLS: Stores the subject choices value for the note requests workflow.
    subject_choices = subject_choices_for(
        subject_catalog, selected_branch, selected_semester
    )
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        # CONTROLS: Stores the selected subject code value for the note requests workflow.
        selected_subject_code = ""


    if request.method == "POST":
        # CONTROLS: Stores the subject code value for the note requests workflow.
        subject_code = request.form.get("subject_code", "").strip().upper()
        # CONTROLS: Stores the module number value for the note requests workflow.
        module_number = request.form.get("module_number", "").strip()
        # CONTROLS: Stores the branch value for the note requests workflow.
        branch = normalize_branch(request.form.get("branch"))
        # CONTROLS: Stores the semester value for the note requests workflow.
        semester = semester_label(request.form.get("semester"))
        # CONTROLS: Stores the resource type value for the note requests workflow.
        resource_type = request.form.get("resource_type", "").strip()
        # CONTROLS: Stores the description value for the note requests workflow.
        description = request.form.get("description", "").strip()
        # CONTROLS: Stores the valid subject codes value for the note requests workflow.
        valid_subject_codes = {
            subject["code"]
            for subject in subject_choices_for(subject_catalog, branch, semester)
        }
        if (
            not subject_code
            or subject_code not in valid_subject_codes
            or module_number not in [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]
            or not branch
            or not semester
            or resource_type not in REQUEST_RESOURCE_TYPES
        ):
            flash("Choose a valid branch, semester, subject, module, and resource type.", "error")
            return redirect(url_for("note_requests"))


        # CONTROLS: Stores the title value for the note requests workflow.
        title = f"{resource_type} - {subject_code} - {module_number}"
        # CONTROLS: Stores the note request value for the note requests workflow.
        note_request = NoteRequest(
            user_id=user.id,
            subject_code=subject_code,
            module_number=module_number,
            branch=branch,
            semester=semester,
            title=title,
            description=description[:2000],
        )
        db.session.add(note_request)
        try:
            db.session.flush()
            remote_user_id = note_rating_user_id(user)
            create_shared_note_request({
                "user_id": remote_user_id or str(user.id),
                "requester_name": str(
                    _activity_user_value(user, "full_name") or ""
                ).strip()[:100],
                "requester_email": str(
                    _activity_user_value(user, "email") or ""
                ).strip().lower() or None,
                "subject_code": subject_code,
                "module_number": module_number,
                "branch": branch,
                "semester": semester,
                "title": title,
                "description": description[:2000],
                "status": "open",
                "local_request_id": note_request.id,
            })
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save a note request to the shared catalog")
            flash("Could not post your request to the shared catalog. Please try again.", "error")
        else:
            flash("Your note request was posted.", "success")
        return redirect(url_for("note_requests"))


    # CONTROLS: Stores the open requests value for the note requests workflow.
    open_requests = (
        NoteRequest.query.filter_by(status="open")
        .order_by(NoteRequest.created_at.desc())
        .limit(100)
        .all()
    )
    # CONTROLS: Stores the recent fulfilled value for the note requests workflow.
    recent_fulfilled = (
        NoteRequest.query.filter_by(status="fulfilled")
        .order_by(NoteRequest.created_at.desc())
        .limit(20)
        .all()
    )
    return render_template(
        "requests.html",
        open_requests=open_requests,
        recent_fulfilled=recent_fulfilled,
        branch_options=BRANCH_OPTIONS,
        semester_options=SEMESTER_OPTIONS,
        module_options=[f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"],
        request_resource_types=REQUEST_RESOURCE_TYPES,
        subject_catalog=subject_catalog,
        subject_choices=subject_choices,
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        selected_subject_code=selected_subject_code,
    )


# CONTROLS: Flask endpoint /profile for the profile feature.
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """User profile and contribution history."""
    # CONTROLS: Stores the user value for the profile workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "POST":
        if user.academic_year:
            flash("Your academic year has already been saved.", "error")
            return redirect(url_for("profile"))
        # CONTROLS: Stores the academic year value for the profile workflow.
        academic_year = request.form.get("academic_year", "").strip()
        if academic_year not in ACADEMIC_YEAR_OPTIONS:
            flash("Choose a valid academic year.", "error")
            return redirect(url_for("profile"))
        # CONTROLS: Stores the profile user value for the profile workflow.
        profile_user = db.session.get(User, user.id)
        if not profile_user:
            flash("Your account could not be loaded. Please sign in again.", "error")
            return redirect(url_for("login"))
        if profile_user.academic_year:
            # CONTROLS: Stores the academic year value for the profile workflow.
            session["academic_year"] = profile_user.academic_year
            flash("Your academic year has already been saved.", "error")
            return redirect(url_for("profile"))
        # CONTROLS: Stores the academic year value for the profile workflow.
        profile_user.academic_year = academic_year
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save the user's academic year")
            flash("Could not save your academic year. Please try again.", "error")
            return redirect(url_for("profile"))
        # CONTROLS: Stores the response value for the profile workflow.
        response = set_auth_session(
            redirect(url_for("profile")),
            session.get("user_id"),
            user.email,
            user.full_name,
            session.get("branch"),
            semester=user.semester,
            section=session.get("section"),
            onboarding_complete=bool(session.get("onboarding_complete")),
            local_user_id=user.id,
            role=user.role,
            academic_year=academic_year,
            preserve_device_session=True,
            gender=getattr(user, "gender", session.get("gender")),
        )
        flash("Your academic year has been saved.", "success")
        return response

    # CONTROLS: Stores the my notes value for the profile workflow.
    my_notes = Note.query.filter_by(user_id=user.id).order_by(Note.created_at.desc()).all()
    profile_is_verified = bool(getattr(user, "is_verified", False))
    profile_teacher_status = str(
        getattr(user, "teacher_status", "")
        or session.get("teacher_status")
        or ""
    ).strip().lower()
    if getattr(user, "auth_user_id", None):
        try:
            user_profile = get_user_profile(user.auth_user_id, user.email) or {}
            profile_is_verified = bool(user_profile.get("is_verified"))
            profile_teacher_status = str(
                user_profile.get("teacher_status") or profile_teacher_status
            ).strip().lower()
        except Exception:
            app.logger.exception("Could not load profile verification status")
    return render_template(
        "profile.html",
        user=user,
        profile_is_verified=profile_is_verified,
        profile_teacher_status=profile_teacher_status,
        notes=my_notes,
        rating_summaries=note_rating_summaries(
            [note.id for note in my_notes],
            user,
        ),
        current_user=user,
        academic_year_options=ACADEMIC_YEAR_OPTIONS,
    )


# CONTROLS: Handles community branch for user for the current NoteVault workflow.
def community_branch_for_user(user):
    # CONTROLS: Stores the selected academic branch code for the community branch for user workflow.
    branch_code = (
        normalize_community_branch(user.branch_code)
        or normalize_community_branch(session.get("branch"))
    )
    if branch_code:
        # CONTROLS: Stores the branch value for the community branch for user workflow.
        session["branch"] = branch_code
    return branch_code


# CONTROLS: Handles community rate limit response for the current NoteVault workflow.
def community_rate_limit_response(user, publishing=False):
    # CONTROLS: Stores the limits value for the community rate limit response workflow.
    limits = [
        ("community-actions", 60, 3600, "Too many community actions. Try again later.")
    ]
    if publishing:
        limits.append(
            ("community-publish", 15, 3600, "You have reached the hourly post limit.")
        )
    for scope, limit, window, message in limits:
        # CONTROLS: Stores the retry after value for the community rate limit response workflow.
        retry_after = consume_rate_limit(scope, user.id, limit, window)
        if retry_after:
            return message, 429, {"Retry-After": str(retry_after)}
    return None



# CONTROLS: Flask endpoint /community for the community feature.
@app.route("/community")
@login_required
def community():
    """Render the authenticated user's cross-branch community feed."""
    try:
        # CONTROLS: Stores the user value for the community workflow.
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Community")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    if not user:
        session.clear()
        return redirect(url_for("login"))
    # CONTROLS: Stores the selected academic branch code for the community workflow.
    branch_code = community_branch_for_user(user)

    try:
        local_posts = (
            CommunityPost.query
            .options(
                load_only(
                    CommunityPost.id,
                    CommunityPost.user_id,
                    CommunityPost.branch_code,
                    CommunityPost.content,
                    CommunityPost.image_path,
                    CommunityPost.created_at,
                ),
                selectinload(CommunityPost.author).load_only(
                    User.id, User.full_name, User.semester, User.auth_user_id
                ),
                selectinload(CommunityPost.replies)
                .load_only(
                    CommunityReply.id,
                    CommunityReply.post_id,
                    CommunityReply.user_id,
                    CommunityReply.content,
                    CommunityReply.created_at,
                )
                .selectinload(CommunityReply.author)
                .load_only(
                    User.id, User.full_name, User.semester, User.auth_user_id
                ),
                selectinload(CommunityPost.likes).load_only(
                    CommunityLike.id, CommunityLike.post_id, CommunityLike.user_id
                ),
            )
            .order_by(CommunityPost.created_at.desc())
            .all()
        )
    except Exception:
        app.logger.exception("Could not load local Community posts")
        db.session.rollback()
        local_posts = []

    invalid_local_posts = [
        post for post in local_posts if getattr(post, "id", None) is None
    ]
    if invalid_local_posts:
        app.logger.warning(
            "Skipping %d local Community posts without an id",
            len(invalid_local_posts),
        )
        local_posts = [
            post for post in local_posts if getattr(post, "id", None) is not None
        ]

    posts = local_posts
    for post in local_posts:
        post.feed_id = f"local-{getattr(post, 'id', None)}"
        post.is_remote_community_post = False

    feed_error = None
    if is_community_feed_configured() or IS_VERCEL:
        try:
            shared_posts = list_community_posts()
        except Exception as error:
            app.logger.exception(
                "Could not load shared Community posts: %r",
                error,
            )
            feed_error = (
                "Community posts are temporarily unavailable. Please try again."
            )
        else:
            posts.extend(shared_posts)
            posts.sort(
                key=lambda post: (
                    getattr(post, "created_at", None).timestamp()
                    if getattr(post, "created_at", None)
                    else 0
                ),
                reverse=True,
            )

    community_profile_ids = set()
    for post in posts:
        if getattr(getattr(post, "author", None), "auth_user_id", None):
            community_profile_ids.add(post.author.auth_user_id)
        for reply in getattr(post, "replies", []):
            if getattr(getattr(reply, "author", None), "auth_user_id", None):
                community_profile_ids.add(reply.author.auth_user_id)
    try:
        community_verification = get_verified_profiles(community_profile_ids)
    except Exception:
        app.logger.exception("Could not load Community verification badges")
        community_verification = {}
    for post in posts:
        author = getattr(post, "author", None)
        if author:
            author.is_verified = bool(
                community_verification.get(str(getattr(author, "auth_user_id", "")))
            )
        for reply in getattr(post, "replies", []):
            reply_author = getattr(reply, "author", None)
            if reply_author:
                reply_author.is_verified = bool(
                    community_verification.get(
                        str(getattr(reply_author, "auth_user_id", ""))
                    )
                )

    # CONTROLS: Stores the liked post ids value for the community workflow.
    liked_post_ids = set()
    local_post_ids = [
        post.id for post in posts
        if not getattr(post, "is_remote_community_post", False)
    ]
    if local_post_ids:
        try:
            # CONTROLS: Stores the liked post ids value for the community workflow.
            liked_post_ids = {
                like.post_id
                for like in CommunityLike.query.join(
                    CommunityPost, CommunityLike.post_id == CommunityPost.id
                )
                .filter(
                    CommunityLike.user_id == user.id,
                    CommunityPost.id.in_(local_post_ids),
                )
                .all()
            }
        except Exception:
            app.logger.exception("Could not load the user's Community likes")
            db.session.rollback()

    for post in posts:
        try:
            # CONTROLS: Stores the image url value for the community workflow.
            image_path = getattr(post, "image_path", None)
            if image_path and str(image_path).strip().lower().startswith(
                ("http://", "https://")
            ):
                post.image_url = image_path
            else:
                post.image_url = (
                    create_community_image_url(image_path) if image_path else None
                )
        except Exception:
            app.logger.exception(
                "Could not load the image for Community post %s",
                getattr(post, "id", "unknown"),
            )
            post.image_url = None

    return render_template(
        "community.html",
        posts=posts,
        liked_post_ids=liked_post_ids,
        current_branch=branch_code or "",
        active_tab="latest" if request.args.get("tab") == "latest" else "home",
        max_content_length=MAX_CONTENT_LENGTH,
        feed_error=feed_error,
    ), 503 if feed_error else 200


# CONTROLS: Flask endpoint /community/posts for the community create post feature.
@app.route("/community/posts", methods=["POST"])
@login_required
def community_create_post():
    # CONTROLS: Stores the user value for the community create post workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to post.", 401
    # CONTROLS: Stores the selected academic branch code for the community create post workflow.
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))
    # CONTROLS: Stores the rate limited value for the community create post workflow.
    rate_limited = community_rate_limit_response(user, publishing=True)
    if rate_limited:
        return rate_limited

    # CONTROLS: Stores the content value for the community create post workflow.
    content = request.form.get("content", "")
    # CONTROLS: Stores the moderation error value for the community create post workflow.
    moderation_error = validate_community_content(
        content, user_id=user.id, check_post_rate=True
    )
    if moderation_error:
        return moderation_error, 400

    # CONTROLS: Stores the image value for the community create post workflow.
    image = request.files.get("image")
    # CONTROLS: Stores the image bytes value for the community create post workflow.
    image_bytes = None
    # CONTROLS: Stores the image extension value for the community create post workflow.
    image_extension = None
    # CONTROLS: Stores the image content type value for the community create post workflow.
    image_content_type = None
    if image and image.filename:
        # CONTROLS: Stores the image extension value for the community create post workflow.
        image_extension = os.path.splitext(secure_filename(image.filename))[1].lower()
        # CONTROLS: Stores the image types value for the community create post workflow.
        image_types = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }
        # CONTROLS: Stores the image content type value for the community create post workflow.
        image_content_type = image_types.get(image_extension)
        # CONTROLS: Stores the image bytes value for the community create post workflow.
        image_bytes = image.read()
        if not image_content_type or len(image_bytes) > 5 * 1024 * 1024:
            return "Choose a PNG, JPG, or WEBP image up to 5 MB.", 400

    # CONTROLS: Stores the image path value for the community create post workflow.
    image_path = None
    if image_bytes is not None:
        try:
            # CONTROLS: Stores the image path value for the community create post workflow.
            image_path = upload_community_image(
                image_bytes, image_extension, image_content_type
            )
        except ValueError as error:
            return str(error), 400
        except Exception:
            app.logger.exception("Could not upload a Community image")
            return "The image could not be uploaded. Please try again.", 503

    if is_community_feed_configured() or IS_VERCEL:
        try:
            insert_shared_community_post(
                branch=branch_code,
                author_name=getattr(user, "full_name", None) or "Community member",
                author_email=getattr(user, "email", None),
                academic_year=getattr(user, "academic_year", None),
                content=content.strip(),
                image_url=image_path,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception:
            if image_path:
                try:
                    delete_community_image(image_path)
                except Exception:
                    app.logger.exception(
                        "Could not clean up an unreferenced Community image"
                    )
            app.logger.exception("Could not save a shared Community post")
            return "Your post could not be saved. Please try again.", 503
    else:
        post = CommunityPost(
            user_id=user.id,
            branch_code=branch_code,
            content=content.strip(),
            image_path=image_path,
        )
        db.session.add(post)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            if image_path:
                try:
                    delete_community_image(image_path)
                except Exception:
                    app.logger.exception(
                        "Could not clean up an unreferenced Community image"
                    )
            app.logger.exception("Could not save a Community post")
            return "Your post could not be saved. Please try again.", 500
    log_user_activity(user, "community_post", content.strip()[:240])
    return redirect(url_for("community"))


# CONTROLS: Flask endpoint /community/posts/<int:post_id>/replies for the community create reply feature.
@app.route("/community/posts/<int:post_id>/replies", methods=["POST"])
@login_required
def community_create_reply(post_id):
    # CONTROLS: Stores the user value for the community create reply workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to reply.", 401
    # CONTROLS: Stores the rate limited value for the community create reply workflow.
    rate_limited = community_rate_limit_response(user, publishing=True)
    if rate_limited:
        return rate_limited

    # CONTROLS: Stores the post value for the community create reply workflow.
    post = CommunityPost.query.filter_by(id=post_id).first()
    if not post:
        return "That post could not be found.", 404
    # CONTROLS: Stores the content value for the community create reply workflow.
    content = request.form.get("content", "")
    # CONTROLS: Stores the moderation error value for the community create reply workflow.
    moderation_error = validate_community_content(content)
    if moderation_error:
        return moderation_error, 400

    # CONTROLS: Stores the reply value for the community create reply workflow.
    reply = CommunityReply(
        post_id=post.id,
        user_id=user.id,
        content=content.strip(),
    )
    db.session.add(reply)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save a Community reply")
        return "Your reply could not be saved. Please try again.", 500
    return redirect(url_for("community", _anchor=f"post-{post.id}"))


# CONTROLS: Flask endpoint /community/posts/<int:post_id>/like for the community toggle like feature.
@app.route("/community/posts/<int:post_id>/like", methods=["POST"])
@login_required
def community_toggle_like(post_id):
    # CONTROLS: Stores the user value for the community toggle like workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to react.", 401
    # CONTROLS: Stores the rate limited value for the community toggle like workflow.
    rate_limited = community_rate_limit_response(user)
    if rate_limited:
        return rate_limited

    # CONTROLS: Stores the post value for the community toggle like workflow.
    post = CommunityPost.query.filter_by(id=post_id).first()
    if not post:
        return "That post could not be found.", 404
    # CONTROLS: Stores the like value for the community toggle like workflow.
    like = CommunityLike.query.filter_by(post_id=post.id, user_id=user.id).first()
    # CONTROLS: Stores the liked value for the community toggle like workflow.
    liked = like is None
    try:
        if like:
            db.session.delete(like)
        else:
            db.session.add(CommunityLike(post_id=post.id, user_id=user.id))
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not update a Community post reaction")
        return "Your reaction could not be saved. Please try again.", 500

    if request.accept_mimetypes.best == "application/json":
        # CONTROLS: Stores the count value for the community toggle like workflow.
        count = CommunityLike.query.filter_by(post_id=post.id).count()
        return jsonify({"liked": liked, "count": count})
    return redirect(url_for("community", _anchor=f"post-{post.id}"))


# CONTROLS: Flask endpoint /community/post/<int:post_id>/edit for the community edit post feature.
@app.route("/community/post/<int:post_id>/edit", methods=["PUT"])
@login_required
def community_edit_post(post_id):
    # CONTROLS: Stores the user value for the community edit post workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return jsonify({"error": "Please log in to edit a post."}), 401
    # CONTROLS: Stores the rate limited value for the community edit post workflow.
    rate_limited = community_rate_limit_response(user)
    if rate_limited:
        return jsonify({"error": rate_limited[0]}), rate_limited[1], rate_limited[2]

    # CONTROLS: Stores the post value for the community edit post workflow.
    post = CommunityPost.query.filter_by(id=post_id).first()
    if not post:
        return jsonify({"error": "That post could not be found."}), 404
    if post.user_id != user.id:
        return jsonify({"error": "You can only edit your own posts."}), 403

    # CONTROLS: Stores the payload value for the community edit post workflow.
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "A post update is required."}), 400
    # CONTROLS: Stores the content value for the community edit post workflow.
    content = payload.get("content")
    # CONTROLS: Stores the moderation error value for the community edit post workflow.
    moderation_error = validate_community_content(content)
    if moderation_error:
        return jsonify({"error": moderation_error}), 400

    # CONTROLS: Stores the content value for the community edit post workflow.
    post.content = content.strip()
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not update a Community post")
        return jsonify({"error": "Your post could not be updated. Please try again."}), 500
    return jsonify({"content": post.content})


# CONTROLS: Flask endpoint /community/posts/<int:post_id>/delete for the community delete post feature.
@app.route("/community/posts/<int:post_id>/delete", methods=["POST"])
@login_required
def community_delete_post(post_id):
    # CONTROLS: Stores the user value for the community delete post workflow.
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to delete a post.", 401
    # CONTROLS: Stores the rate limited value for the community delete post workflow.
    rate_limited = community_rate_limit_response(user)
    if rate_limited:
        return rate_limited
    # CONTROLS: Stores the post value for the community delete post workflow.
    post = CommunityPost.query.filter_by(id=post_id).first()
    if not post:
        return "That post could not be found.", 404
    if post.user_id != user.id:
        return "You can only delete your own posts.", 403
    # CONTROLS: Stores the image path value for the community delete post workflow.
    image_path = post.image_path
    try:
        db.session.delete(post)
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not delete a Community post")
        return "The post could not be deleted. Please try again.", 500
    if image_path:
        try:
            delete_community_image(image_path)
        except Exception:
            app.logger.exception("Could not remove a deleted Community image")
    if request.accept_mimetypes.best == "application/json":
        return jsonify({"deleted": True, "post_id": post.id})
    return redirect(url_for("community"))


# ==================================================
# 9. CURRICULUM & NOTES REST APIs
# ==================================================

# CONTROLS: Flask endpoint /api/curriculum/branches for the api branches feature.
@app.route("/api/curriculum/branches")
def api_branches():
    """Return all active branches."""
    # CONTROLS: Stores the branches value for the api branches workflow.
    branches = Branch.query.filter_by(is_active=True).all()
    return jsonify([
        {**branch.to_dict(), "code": "CV" if branch.code == "CE" else branch.code}
        for branch in branches
    ])


# CONTROLS: Flask endpoint /api/curriculum/subjects for the api subjects feature.
@app.route("/api/curriculum/subjects")
def api_subjects():
    """Return subjects for a given branch and semester."""
    # CONTROLS: Stores the branch value for the api subjects workflow.
    branch = curriculum_branch_code(normalize_branch(request.args.get("branch")) or "")
    # CONTROLS: Stores the semester value for the api subjects workflow.
    semester = parse_semester_number(request.args.get("semester"))

    if not branch or not semester:
        return jsonify({"error": "branch and semester are required"}), 400

    # CONTROLS: Stores the subjects value for the api subjects workflow.
    subjects = (
        Subject.query.filter_by(branch_code=branch, semester=semester)
        .order_by(Subject.code)
        .all()
    )
    return jsonify([s.to_dict() for s in subjects])


# CONTROLS: Flask endpoint /api/curriculum/modules for the api modules feature.
@app.route("/api/curriculum/modules")
def api_modules():
    """Return the 5 modules for a given subject."""
    # CONTROLS: Stores the subject id value for the api modules workflow.
    subject_id = request.args.get("subject_id", type=int)
    if not subject_id:
        return jsonify({"error": "subject_id is required"}), 400

    # CONTROLS: Stores the modules value for the api modules workflow.
    modules = (
        Module.query.filter_by(subject_id=subject_id)
        .order_by(Module.module_number)
        .all()
    )
    return jsonify([m.to_dict() for m in modules])


# CONTROLS: Flask endpoint /api/notes for the api notes feature.
@app.route("/api/notes")
def api_notes():
    """Return verified notes for a curriculum module or metadata filters."""
    # CONTROLS: Stores the module id value for the api notes workflow.
    module_id = request.args.get("module_id", type=int)
    # CONTROLS: Stores the query value for the api notes workflow.
    query = Note.query.filter_by(is_verified=True)
    if module_id:
        # CONTROLS: Stores the module value for the api notes workflow.
        module = db.session.get(Module, module_id)
        if not module:
            return jsonify([])
        # CONTROLS: Stores the subject code value for the api notes workflow.
        subject_code = base_subject_code(module.subject.code, module.subject.branch_code)
        # CONTROLS: Stores the full syllabus filter value for the api notes workflow.
        full_syllabus_filter = (
            (Note.subject_code == subject_code)
            & (Note.branch == ("CV" if module.subject.branch_code == "CE" else module.subject.branch_code))
            & (Note.semester == f"Sem {module.subject.semester}")
            & (Note.module_number == "Full Syllabus")
        )
        # CONTROLS: Stores the query value for the api notes workflow.
        query = query.filter(or_(Note.module_id == module_id, full_syllabus_filter))
    else:
        # CONTROLS: Stores the branch value for the api notes workflow.
        branch = normalize_branch(request.args.get("branch"))
        # CONTROLS: Stores the semester value for the api notes workflow.
        semester = semester_label(request.args.get("semester"))
        # CONTROLS: Stores the module number value for the api notes workflow.
        module_number = request.args.get("module_number", "").strip()
        # CONTROLS: Stores the resource type value for the api notes workflow.
        resource_type = normalize_resource_type(request.args.get("resource_type"))
        # CONTROLS: Stores the keyword value for the api notes workflow.
        keyword = request.args.get("q", "").strip()[:100]
        if branch:
            # CONTROLS: Stores the query value for the api notes workflow.
            query = query.filter_by(branch=branch)
        if semester:
            # CONTROLS: Stores the query value for the api notes workflow.
            query = query.filter_by(semester=semester)
        if module_number:
            # CONTROLS: Stores the query value for the api notes workflow.
            query = query.filter_by(module_number=module_number)
        if resource_type:
            # CONTROLS: Stores the query value for the api notes workflow.
            query = query.filter_by(resource_type=resource_type)
        if keyword:
            # CONTROLS: Stores the term value for the api notes workflow.
            term = f"%{keyword}%"
            # CONTROLS: Stores the query value for the api notes workflow.
            query = query.filter(
                or_(Note.title.ilike(term), Note.description.ilike(term), Note.subject_code.ilike(term))
            )
    # CONTROLS: Stores the notes value for the api notes workflow.
    notes = query.order_by(Note.created_at.desc()).limit(200).all()
    return jsonify([n.to_dict() for n in notes])


# ==================================================
# 10. APPLICATION RUNNER
# ==================================================

if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )
