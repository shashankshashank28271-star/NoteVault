"""
NoteVault — Academic Notes Sharing Platform (RRCE)
Flask application for academic resources, syllabus tracking, and community contributions.
"""

import hashlib
import json
import os
import re
import secrets
import sqlite3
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
    jsonify,
    redirect,
    render_template,
    request,
    Response,
    send_file,
    send_from_directory,
    session,
    stream_with_context,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError
from sqlalchemy import or_
from sqlalchemy.orm import load_only, selectinload
from itsdangerous import BadSignature, URLSafeTimedSerializer

from curriculum import (
    BRANCHES_DATA,
    REQUEST_RESOURCE_TYPES,
    seed_curriculum_data,
    subject_catalog_data,
)
from models import (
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
    delete_auth_session,
    exchange_oauth_code,
    get_user_profile,
    get_user_from_access_token,
    save_user_profile,
    sign_in_with_password,
    sign_up_with_password,
    store_auth_session,
    start_google_oauth,
    verify_email_token,
)
from services.note_repository import (
    get_note_record,
    insert_note_record,
    remove_note_record,
    set_note_active,
    top_contributors as get_top_contributors,
    update_cached_content,
    find_cached_content,
)
from services.moderation_service import (
    BLOCKED_MESSAGE,
    MAX_CONTENT_LENGTH,
    POST_RATE_LIMIT_MESSAGE,
    validate_community_content,
)
from services.storage_service import (
    create_community_image_url,
    create_pdf_url,
    delete_community_image,
    delete_pdf,
    delete_google_drive_file,
    download_google_drive_file,
    google_drive_upload_configuration,
    log_note_activity,
    make_google_drive_file_public,
    upload_community_image,
    upload_file,
    verify_google_drive_file,
    validate_document_signature,
)

# ==================================================
# 1. APPLICATION SETUP & CONFIGURATION
# ==================================================

load_dotenv()
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
IS_VERCEL = bool(os.environ.get("VERCEL"))
SECRET_KEY = (
    os.environ.get("NOTEVAULT_SECRET_KEY")
    or os.environ.get("SECRET_KEY")
    or "notevault-prod-static-key-2026"
)
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
if DATABASE_URL and DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1,
    )
INSTANCE_DIR = "/tmp" if IS_VERCEL else os.path.join(BASE_DIR, "instance")
UPLOAD_FOLDER = (
    "/tmp/uploads"
    if IS_VERCEL
    else os.path.join(BASE_DIR, "uploads", "notes")
)
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB max document size
SEMESTER_OPTIONS = [f"Sem {number}" for number in range(1, 9)]
BRANCH_OPTIONS = ("CSE", "ISE", "ECE", "AIML", "ME", "CV", "EEE")
RESOURCE_TYPES = ("Study Notes", "PYQ Paper", "Lab Manual")
ACADEMIC_YEAR_OPTIONS = ("1st Year", "2nd Year", "3rd Year", "4th Year")
PASSWORD_SPECIAL_CHARACTERS = '!@#$%^&*(),.?":{}|<>_-+='
COMMUNITY_BRANCHES = tuple(
    {
        "code": "CV" if branch["code"] == "CE" else branch["code"],
        "label": "Civil" if branch["code"] in {"CE", "CV"} else branch["code"],
    }
    for branch in BRANCHES_DATA
)
COMMUNITY_BRANCH_CODES = {branch["code"] for branch in COMMUNITY_BRANCHES}


def normalize_community_branch(value):
    branch_code = str(value or "").strip().upper()
    if branch_code == "CE":
        branch_code = "CV"
    return branch_code if branch_code in COMMUNITY_BRANCH_CODES else None


if not IS_VERCEL:
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = SECRET_KEY
sqlite_database_uri = (
    "sqlite:////tmp/notevault.db"
    if IS_VERCEL
    else f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}"
)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SQLALCHEMY_DATABASE_URI=DATABASE_URL or sqlite_database_uri,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    UPLOAD_FOLDER=UPLOAD_FOLDER,
    MAX_CONTENT_LENGTH=MAX_FILE_SIZE_BYTES,
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    SESSION_COOKIE_PATH="/",
)

db.init_app(app)

_RATE_LIMIT_LOCK = Lock()
_RATE_LIMIT_BUCKETS = {}
_RATE_LIMIT_LAST_PRUNE = 0.0


def consume_rate_limit(scope, identity, limit, window_seconds):
    """Return seconds until retry is allowed, or None when under the limit."""
    if app.testing:
        return None

    global _RATE_LIMIT_LAST_PRUNE
    now = monotonic()
    key = (str(scope), str(identity))
    with _RATE_LIMIT_LOCK:
        bucket = _RATE_LIMIT_BUCKETS.setdefault(
            key,
            {"timestamps": deque(), "window": window_seconds},
        )
        timestamps = bucket["timestamps"]
        while timestamps and now - timestamps[0] >= window_seconds:
            timestamps.popleft()
        if len(timestamps) >= limit:
            return max(1, ceil(window_seconds - (now - timestamps[0])))

        timestamps.append(now)
        if now - _RATE_LIMIT_LAST_PRUNE >= 60:
            for bucket_key, stored in list(_RATE_LIMIT_BUCKETS.items()):
                stored_times = stored["timestamps"]
                while stored_times and now - stored_times[0] >= stored["window"]:
                    stored_times.popleft()
                if not stored_times:
                    _RATE_LIMIT_BUCKETS.pop(bucket_key, None)
            _RATE_LIMIT_LAST_PRUNE = now

    return None


def request_client_ip():
    return request.remote_addr or (
        request.access_route[0] if request.access_route else "unknown"
    )


@app.after_request
def cache_static_assets(response):
    if request.endpoint == "static":
        response.headers["Cache-Control"] = "public, max-age=3600"
    return response


# ==================================================
# 2. DATABASE INITIALIZATION & AUTO-SEED
# ==================================================


def migrate_existing_schema():
    """Upgrade the existing SQLite database without dropping user data."""
    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:"):
        return
    database_path = os.path.join(INSTANCE_DIR, "notevault.db")
    with sqlite3.connect(database_path, timeout=30) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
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

            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "points" in user_columns:
                connection.execute("ALTER TABLE users DROP COLUMN points")

            note_info = list(connection.execute("PRAGMA table_info(notes)"))
            note_columns = {row[1] for row in note_info}
            module_id_info = next((row for row in note_info if row[1] == "module_id"), None)
            module_id_is_required = bool(module_id_info and module_id_info[3])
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
                    is_verified BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL
                )
                """
            )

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
            destination_columns = (
                "id", "title", "description", "module_id", "user_id", "uploader_role",
                "semester", "branch", "subject_code", "module_number", "resource_type",
                "exam_year", "file_path", "file_url", "original_filename", "file_size",
                "content_type",
                "file_hash", "page_count", "upvotes", "downloads", "is_verified", "created_at",
            )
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
    if Branch.query.count() == 0:
        app.logger.info("Database empty. Seeding RRCE 2026-2027 curriculum...")
        seed_curriculum_data()


@app.cli.command("init-db")
def init_db_command():
    """CLI helper to recreate and seed the database."""
    db.drop_all()
    db.create_all()
    seed_curriculum_data()
    print("Database tables created and RRCE curriculum seeded successfully!")


# ==================================================
# 3. PDF VALIDATION HELPER
# ==================================================

def validate_upload_file(file_storage):
    """Validate a PDF or DOCX upload and extract its plain text locally."""
    if not file_storage or not file_storage.filename:
        return False, "No file was selected for upload.", None

    filename = secure_filename(file_storage.filename.strip())
    if not filename:
        return False, "The selected filename is invalid.", None
    _, extension = os.path.splitext(filename)
    extension = extension.lower()
    if extension not in {".pdf", ".docx"}:
        return False, "Invalid file format. Only PDF and DOCX documents are permitted.", None

    file_bytes = file_storage.read()
    file_size = len(file_bytes)
    file_storage.seek(0)

    if file_size == 0:
        return False, "The selected file is empty (0 bytes).", None

    if file_size > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        return False, f"File exceeds the maximum allowed size of {max_mb} MB.", None

    try:
        validate_document_signature(filename, file_bytes)
    except ValueError as error:
        return False, str(error), None

    sha256_hash = hashlib.sha256(file_bytes).hexdigest()
    try:
        if extension == ".pdf":
            import pymupdf as fitz
            from pypdf import PdfReader

            with fitz.open(stream=file_bytes, filetype="pdf") as document:
                if document.is_encrypted:
                    return False, "Password-protected PDFs cannot be uploaded.", None
                page_count = document.page_count
                if page_count < 1:
                    return False, "The PDF file contains no pages.", None
                document.load_page(0).get_text("text")
            reader = PdfReader(BytesIO(file_bytes), strict=False)
            if reader.is_encrypted:
                return False, "Password-protected PDFs cannot be uploaded.", None
            extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            content_type = "application/pdf"
        else:
            from docx import Document

            document = Document(BytesIO(file_bytes))
            text_parts = [paragraph.text for paragraph in document.paragraphs]
            text_parts.extend(
                cell.text
                for table in document.tables
                for row in table.rows
                for cell in row.cells
            )
            extracted_text = "\n".join(part for part in text_parts if part.strip())
            page_count = 0
            content_type = (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
    except Exception:
        kind = "PDF" if extension == ".pdf" else "DOCX"
        return False, f"{kind} verification failed: The file is corrupted or unreadable.", None

    return True, None, {
        "page_count": page_count,
        "file_size": file_size,
        "file_hash": sha256_hash,
        "original_filename": filename,
        "content_type": content_type,
        "extracted_text": extracted_text,
    }


# ==================================================
# 4. AUTHENTICATION & HELPERS
# ==================================================

def get_current_user():
    """Build the current user from the signed session, migrating legacy sessions once."""
    if getattr(g, "_current_user_loaded", False):
        return g._current_user

    if not session.get("user_id"):
        restore_auth_session_from_cookie()
    user_id = session.get("user_id")
    email = str(session.get("email") or "").strip().lower()

    local_user_id = session.get("local_user_id")

    if user_id and email and not local_user_id:
        identity = auth_identity_from_cookie()
        if identity and identity["user_id"] == str(user_id):
            local_user_id = identity.get("local_user_id")
            for key in (
                "full_name",
                "branch",
                "semester",
                "section",
                "role",
                "academic_year",
            ):
                if key not in session and identity.get(key) is not None:
                    session[key] = identity[key]
            if local_user_id:
                session["local_user_id"] = local_user_id

    if user_id and email and local_user_id:
        branch_code = normalize_community_branch(session.get("branch"))
        semester = parse_semester_number(session.get("semester")) or 1
        user = SimpleNamespace(
            id=int(local_user_id),
            auth_user_id=None if str(user_id).isdecimal() else str(user_id),
            full_name=str(session.get("full_name") or "").strip()[:100],
            email=email,
            role=session.get("role") or "student",
            branch=session.get("branch"),
            branch_code="CE" if branch_code == "CV" else branch_code,
            semester=semester,
            section=session.get("section"),
            academic_year=session.get("academic_year"),
        )
    elif user_id and email:
        # Older signed identities predate local_user_id; resolve and persist it once.
        user = _resolve_local_user(user_id, email)
        if user:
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
                    session[key] = value
    else:
        identity = signed_identity_from_cookies()
        user = (
            _resolve_local_user(identity["user_id"], identity["email"])
            if identity
            else None
        )
        if user and identity:
            set_authenticated_session(user, identity["email"])

    g._current_user = user
    g._current_user_loaded = True
    return user


def has_authenticated_session():
    """Check the signed Flask session without resolving the local user record."""
    if not session.get("user_id"):
        restore_auth_session_from_cookie()
    return bool(
        session.get("user_id")
        and session.get("email")
        and not has_pending_onboarding_session()
    )


def _resolve_local_user(user_id, email):
    if isinstance(user_id, int) or (
        isinstance(user_id, str) and user_id.isdecimal()
    ):
        user = db.session.get(User, int(user_id))
        if user and (not email or user.email.strip().lower() == email):
            return user
        return None

    if not isinstance(user_id, str) or not user_id or not email:
        return None
    user = User.query.filter_by(auth_user_id=user_id).first()
    if user and user.email.strip().lower() == email:
        return user
    user = User.query.filter_by(email=email).first()
    if user and (
        not user.auth_user_id or user.auth_user_id == user_id
    ):
        return user
    return None


def has_pending_onboarding_session():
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


def parse_semester_number(raw_value):
    match = re.fullmatch(r"(?:SEM(?:ESTER)?\s*)?([1-8])", str(raw_value or "").strip(), re.I)
    return int(match.group(1)) if match else None


def semester_label(raw_value):
    number = parse_semester_number(raw_value)
    return f"Sem {number}" if number else None


def normalize_branch(raw_value):
    branch = str(raw_value or "").strip().upper()
    return branch if branch in BRANCH_OPTIONS else None


def curriculum_branch_code(branch):
    return "CE" if branch == "CV" else branch


def base_subject_code(code, branch_code=None):
    code = str(code or "").strip().upper()
    suffixes = {branch_code, "CE" if branch_code == "CV" else branch_code}
    for suffix in suffixes:
        if suffix and code.endswith(f"-{suffix}"):
            return code[: -(len(suffix) + 1)]
    return code


def curriculum_subject_catalog():
    """Return curriculum subject choices for the branch/semester selectors."""
    return subject_catalog_data()


def subject_choices_for(catalog, branch=None, semester=None):
    branches = (branch,) if branch else BRANCH_OPTIONS
    choices = []
    seen_codes = set()
    for branch_code in branches:
        branch_catalog = catalog.get(branch_code, {})
        semesters = (semester,) if semester else SEMESTER_OPTIONS
        for semester_label_value in semesters:
            for subject in branch_catalog.get(semester_label_value, []):
                if subject["code"] not in seen_codes:
                    choices.append(subject)
                    seen_codes.add(subject["code"])
    return choices


def normalize_resource_type(raw_value):
    value = str(raw_value or "").strip()
    legacy_map = {
        "notes": "Study Notes",
        "pyq": "PYQ Paper",
        "important_questions": "Study Notes",
    }
    value = legacy_map.get(value.lower(), value)
    return value if value in RESOURCE_TYPES else None


def storage_error_reason(error):
    reason = str(error).strip() or type(error).__name__
    for variable in ("SUPABASE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
        secret = os.getenv(variable)
        if secret:
            reason = reason.replace(secret, "[redacted]")
    return " ".join(reason.split())[:300]


def resolve_note_pdf_url(note):
    if note.file_path.startswith("drive:"):
        file_id = note.file_path.removeprefix("drive:")
        return f"https://drive.google.com/file/d/{file_id}/preview"
    if note.file_path.startswith("notes/"):
        signed_url = create_pdf_url(note.file_path)
        if note.file_url != signed_url:
            note.file_url = signed_url
            db.session.commit()
        return signed_url
    return url_for("preview_note_pdf", note_id=note.id, _external=True)


def drive_note_response(note, as_attachment=False):
    file_id = note.file_path.removeprefix("drive:")
    drive_response = download_google_drive_file(file_id)
    safe_name = secure_filename(note.original_filename) or "study-material"

    def stream_document():
        try:
            for chunk in drive_response.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            drive_response.close()

    response = Response(
        stream_with_context(stream_document()),
        mimetype=note.content_type,
    )
    response.headers["Content-Disposition"] = (
        f'{"attachment" if as_attachment else "inline"}; filename="{safe_name}"'
    )
    response.headers["Content-Length"] = str(note.file_size)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def contributor_data():
    try:
        contributors = get_top_contributors()
        if not isinstance(contributors, list):
            raise TypeError("Top contributors query did not return a list")
        return contributors, None
    except Exception:
        app.logger.exception("Could not load active NoteVault contributors from Supabase")
        return [], "Top contributors are temporarily unavailable."


def login_required(f):
    """Enforce authentication on protected routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("user_id"):
            restore_auth_session_from_cookie()
        if not has_authenticated_session():
            if signed_identity_from_cookies() and get_current_user():
                return f(*args, **kwargs)
            if has_pending_onboarding_session() or signed_identity_from_cookies():
                return redirect(url_for("onboarding"))
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function


@app.context_processor
def inject_user_context():
    """Make current_user and is_authenticated available across all templates."""
    user = g._current_user if getattr(g, "_current_user_loaded", False) else None
    return {
        "current_user": user,
        "is_authenticated": has_authenticated_session(),
    }


@app.template_filter("relative_time")
def relative_time(value):
    if not value:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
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
def community_branch_label(branch_code):
    if branch_code in {"CV", "CE"}:
        return "Civil"
    return branch_code or "Branch"


@app.template_filter("initials")
def user_initials(full_name):
    return "".join(
        name[0] for name in str(full_name or "").split()[:2]
    ).upper() or "?"


def auth_response_value(response, key):
    if isinstance(response, dict):
        return response.get(key)
    return getattr(response, key, None)


def auth_error_message(error):
    message = str(error).strip() or type(error).__name__
    for variable in (
        "NOTEVAULT_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_ANON_KEY",
        "SUPABASE_KEY",
    ):
        secret = os.getenv(variable)
        if secret:
            message = message.replace(secret, "[redacted]")
    message = re.sub(
        r"(?i)\b(access_token|refresh_token|code_verifier|auth_code|token_hash)"
        r"([=:]\s*)[^\s&,\"']+",
        r"\1\2[redacted]",
        message,
    )
    message = re.sub(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b",
        "[redacted-token]",
        message,
    )
    return " ".join(message.split())[:500]


def _local_user_from_profile(profile, supabase_user_id, email):
    full_name = str(profile.get("full_name") or "").strip()
    branch_code = str(profile.get("branch") or "").strip().upper()
    if branch_code == "CV":
        branch_code = "CE"
    semester = parse_semester_number(profile.get("semester"))
    academic_year = academic_year_for_semester(semester) if semester else None
    if (
        not full_name
        or len(full_name) > 100
        or not db.session.get(Branch, branch_code)
        or not semester
        or academic_year not in ACADEMIC_YEAR_OPTIONS
    ):
        raise ValueError("The saved profile is missing valid onboarding information.")

    user = User.query.filter_by(auth_user_id=supabase_user_id).first()
    if not user:
        user = User.query.filter_by(email=email).first()
    if not user:
        user = User(
            full_name=full_name,
            email=email,
            password_hash=generate_password_hash(secrets.token_urlsafe(32)),
            role="student",
        )
        db.session.add(user)

    user.auth_user_id = supabase_user_id
    user.email = email
    user.full_name = full_name
    user.branch_code = branch_code
    user.semester = semester
    user.academic_year = academic_year
    db.session.commit()
    return user


def set_authenticated_session(
    user,
    email,
    supabase_user_id=None,
):
    session.clear()
    authenticated_id = supabase_user_id or user.auth_user_id
    session["user_id"] = str(authenticated_id) if authenticated_id else user.id
    session["email"] = str(email).strip().lower()[:120]
    session["full_name"] = str(user.full_name or "").strip()[:100]
    branch_code = normalize_community_branch(user.branch_code)
    session["branch"] = branch_code
    session["local_user_id"] = int(user.id)
    if user.role and user.role != "student":
        session["role"] = user.role
    session["semester"] = user.semester
    if user.academic_year:
        session["academic_year"] = user.academic_year
    session.permanent = True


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
):
    session.clear()
    session.permanent = True
    session["user_id"] = str(user_id)
    session["email"] = str(email or "").strip().lower()[:120]
    session["full_name"] = str(full_name or "").strip()[:100]
    session["branch"] = branch
    if role and role != "student":
        session["role"] = role
    if semester is not None:
        session["semester"] = semester
    if section is not None:
        session["section"] = section
    if local_user_id is not None:
        session["local_user_id"] = int(local_user_id)
    if academic_year is not None:
        session["academic_year"] = academic_year
    if onboarding_complete:
        session["onboarding_complete"] = True
    payload = {
        "uid": str(user_id),
        "email": session["email"],
        "name": session["full_name"],
        "branch": branch,
    }
    if semester is not None:
        payload["semester"] = semester
    if section is not None:
        payload["section"] = section
    if local_user_id is not None:
        payload["lid"] = int(local_user_id)
    if role and role != "student":
        payload["r"] = role
    if academic_year is not None:
        payload["ay"] = academic_year
    if onboarding_complete:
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


def profile_has_completed_onboarding(profile):
    return bool(
        profile
        and str(profile.get("branch") or "").strip()
        and parse_semester_number(profile.get("semester"))
    )


def completed_profile_redirect(user_id, email, profile, fallback_full_name=""):
    profile = dict(profile)
    profile["full_name"] = (
        str(profile.get("full_name") or "").strip()
        or str(fallback_full_name or "").strip()
        or str(email).split("@", 1)[0]
    )
    user = _local_user_from_profile(profile, str(user_id), email)
    semester = parse_semester_number(profile.get("semester"))
    section = str(profile.get("section") or "").strip()
    return set_auth_session(
        redirect(url_for("dashboard")),
        user_id,
        email,
        user.full_name,
        normalize_community_branch(user.branch_code),
        semester=semester,
        section=section,
        onboarding_complete=True,
        local_user_id=user.id,
        role=user.role,
        academic_year=user.academic_year,
    )


def auth_identity_from_cookie():
    cookie_value = request.cookies.get("nv_auth")
    if not cookie_value:
        return None
    try:
        payload = URLSafeTimedSerializer(SECRET_KEY).loads(
            cookie_value,
            max_age=604800,
        )
    except BadSignature:
        return None
    if not isinstance(payload, dict):
        return None
    user_id = payload.get("uid")
    email = payload.get("email")
    full_name = payload.get("name")
    branch = payload.get("branch")
    semester = payload.get("semester")
    section = payload.get("section")
    onboarding_complete = payload.get("onboarding_complete")
    local_user_id = payload.get("lid")
    role = payload.get("r", "student")
    academic_year = payload.get("ay")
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
            academic_year is not None
            and (not isinstance(academic_year, str) or len(academic_year) > 20)
        )
    ):
        return None
    identity = {
        "user_id": user_id,
        "email": email,
        "full_name": full_name,
        "branch": branch,
    }
    if semester is not None:
        identity["semester"] = semester
    if section is not None:
        identity["section"] = section
    if onboarding_complete is not None:
        identity["onboarding_complete"] = onboarding_complete
    if local_user_id is not None:
        identity["local_user_id"] = local_user_id
    if "r" in payload:
        identity["role"] = role
    if academic_year is not None:
        identity["academic_year"] = academic_year
    return identity


def restore_auth_session_from_cookie():
    if session.get("user_id"):
        return False
    identity = auth_identity_from_cookie()
    if not identity:
        return False
    session.clear()
    session.permanent = True
    session["user_id"] = identity["user_id"]
    session["email"] = identity["email"]
    session["full_name"] = identity["full_name"]
    session["branch"] = identity["branch"]
    for key in (
        "semester",
        "section",
        "onboarding_complete",
        "local_user_id",
        "role",
        "academic_year",
    ):
        if key in identity:
            session[key] = identity[key]
    return True


def set_pending_onboarding_session(
    supabase_user_id,
    email,
    auth_session,
    full_name=None,
):
    store_auth_session(supabase_user_id, auth_session)
    session.clear()
    session["user_id"] = str(supabase_user_id)
    session["email"] = email
    session["full_name"] = (full_name or "").strip()[:100]
    session.permanent = True


def pending_auth_session_id(supabase_user_id):
    auth_session = (
        SupabaseAuthSession.query
        .filter_by(supabase_user_id=str(supabase_user_id))
        .order_by(SupabaseAuthSession.created_at.desc())
        .first()
    )
    return auth_session.session_id if auth_session else None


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
    })


def restore_onboarding_session(token, fallback_user_id, fallback_email):
    if not token:
        return None
    try:
        payload = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt="notevault-onboarding",
        ).loads(token, max_age=int(app.permanent_session_lifetime.total_seconds()))
    except BadSignature:
        return None

    if not isinstance(payload, dict):
        return None
    required_values = (
        payload.get("user_id"),
        payload.get("email"),
    )
    if not all(isinstance(value, str) and value for value in required_values):
        return None
    auth_session_id = payload.get("auth_session_id")
    if auth_session_id is not None and not isinstance(auth_session_id, str):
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
    }


def set_signed_identity_cookies(response, user_id, email, full_name):
    identity = {
        "nv_uid": str(user_id),
        "nv_email": str(email).strip().lower(),
        "nv_name": str(full_name or "").strip()[:100],
    }
    for cookie_name, value in identity.items():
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


def clear_pkce_verifier_cookie(response):
    response.delete_cookie(
        "nv_pkce",
        path="/",
        secure=bool(os.environ.get("VERCEL")),
        httponly=True,
        samesite="Lax",
    )
    return response


def signed_identity_from_cookies():
    identity = {}
    for cookie_name, field_name in (
        ("nv_uid", "user_id"),
        ("nv_email", "email"),
        ("nv_name", "full_name"),
    ):
        cookie_value = request.cookies.get(cookie_name)
        if not cookie_value:
            return None
        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt=f"notevault-{cookie_name}",
        )
        try:
            identity[field_name] = serializer.loads(
                cookie_value,
                max_age=int(app.permanent_session_lifetime.total_seconds()),
            )
        except BadSignature:
            return None

    user_id = identity["user_id"]
    email = identity["email"]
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


def restore_pending_identity(user_id, email, full_name=""):
    session.clear()
    session["user_id"] = str(user_id)
    session["email"] = str(email).strip().lower()
    session["full_name"] = str(full_name or "")[:100]
    session.permanent = True


def clear_signed_identity_cookies(response):
    for cookie_name in ("nv_uid", "nv_email", "nv_name"):
        response.delete_cookie(
            cookie_name,
            path="/",
            secure=app.config["SESSION_COOKIE_SECURE"],
            httponly=True,
            samesite="Lax",
        )
    return response


def clear_auth_cookie(response):
    response.delete_cookie(
        "nv_auth",
        path="/",
        secure=bool(os.environ.get("VERCEL")),
        httponly=True,
        samesite="Lax",
    )
    return response


def complete_supabase_auth(auth_user, auth_session):
    user_id = auth_response_value(auth_user, "id")
    email = str(auth_response_value(auth_user, "email") or "").strip().lower()
    if not user_id or not email or len(email) > 120:
        raise ValueError("Supabase did not return a valid user identity.")

    user_metadata = auth_response_value(auth_user, "user_metadata") or {}
    profile = get_user_profile(user_id, email)
    if profile_has_completed_onboarding(profile):
        full_name = (
            profile.get("full_name")
            or user_metadata.get("full_name")
            or user_metadata.get("name")
            or str(email).split("@", 1)[0]
        )
        response = completed_profile_redirect(
            user_id,
            email,
            profile,
            full_name,
        )
        return set_signed_identity_cookies(
            response,
            user_id,
            email,
            full_name,
        )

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
    )
    return set_signed_identity_cookies(
        redirect(url_for("onboarding")),
        user_id,
        email,
        full_name,
    )


def validate_signup_password(password):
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

@app.route("/")
def home():
    """Landing page."""
    cacheable = not has_authenticated_session() and not session.get("_flashes")
    response = app.make_response(render_template("index.html"))
    if cacheable:
        response.headers["Cache-Control"] = (
            "public, s-maxage=120, stale-while-revalidate=600"
        )
    else:
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    """Sign in with a confirmed Supabase email/password account."""
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    if has_authenticated_session():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        retry_after = consume_rate_limit("auth", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many sign-in attempts. Please wait and try again.", "error")
            return render_template("login.html", auth_view="signin"), 429, {
                "Retry-After": str(retry_after)
            }

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Enter your email and password.", "error")
            return render_template("login.html", auth_view="signin")

        if app.config.get("AUTH_TEST_LOCAL_LOGIN"):
            local_user = User.query.filter_by(email=email).first()
            if local_user:
                if check_password_hash(local_user.password_hash, password):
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
                    )
                    return response
                flash("Invalid email or password. Please try again.", "error")
                return render_template("login.html", auth_view="signin")

        try:
            auth_response = sign_in_with_password(email, password)
        except Exception as error:
            app.logger.exception("Supabase email sign-in failed")
            flash(auth_error_message(error), "error")
            return render_template("login.html", auth_view="signin")

        auth_user = auth_response_value(auth_response, "user")
        auth_session = auth_response_value(auth_response, "session")
        if not auth_user or not auth_session:
            flash("Please verify your email address before signing in.", "error")
            return render_template("login.html", auth_view="signin")
        confirmed_at = (
            auth_response_value(auth_user, "email_confirmed_at")
            or auth_response_value(auth_user, "confirmed_at")
        )
        if not confirmed_at:
            flash("Please verify your email address before signing in.", "error")
            return render_template("login.html", auth_view="signin")
        try:
            return complete_supabase_auth(auth_user, auth_session)
        except Exception as error:
            db.session.rollback()
            app.logger.exception("Could not complete the Supabase sign-in")
            flash(auth_error_message(error), "error")
            return render_template("login.html", auth_view="signin"), 503

    return render_template(
        "login.html",
        auth_view=request.args.get("view", "signin"),
    )


@app.route("/signup", methods=["GET", "POST"])
def signup():
    """Create an email/password account through Supabase Auth."""
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    if has_authenticated_session():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        retry_after = consume_rate_limit("auth", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many sign-up attempts. Please wait and try again.", "error")
            return render_template("login.html", auth_view="signup"), 429, {
                "Retry-After": str(retry_after)
            }

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 120:
            flash("Enter a valid email address.", "error")
            return render_template("login.html", auth_view="signup")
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

        callback_url = url_for("auth_callback", _external=True)
        try:
            sign_up_with_password(email, password, callback_url)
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


@app.route("/register", methods=["GET", "POST"])
def register():
    """Keep the former registration URL as an alias for the new sign-up view."""
    return signup()


@app.route("/auth/google")
def auth_google():
    if has_authenticated_session():
        return redirect(url_for("dashboard"))
    if has_pending_onboarding_session():
        return redirect(url_for("onboarding"))
    try:
        callback_url = url_for("auth_callback", _external=True)
        session["google_oauth_pending"] = True
        session.permanent = True
        response = start_google_oauth(
            callback_url,
            query_params={"prompt": "select_account"},
        )
        if not session.get("pkce_code_verifier"):
            raise RuntimeError("Supabase did not create an OAuth code verifier.")
        oauth_url = auth_response_value(response, "url")
        if not oauth_url:
            raise RuntimeError("Supabase did not return a Google OAuth URL.")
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


@app.route("/auth/callback", methods=["GET", "POST"])
def auth_callback():
    session.permanent = True
    if request.method == "POST":
        if not session.get("google_oauth_pending"):
            flash("Google sign-in was not started in this browser session.", "error")
            return clear_pkce_verifier_cookie(redirect(url_for("login")))
        payload = request.get_json(silent=True) or {}
        access_token = payload.get("access_token")
        refresh_token = payload.get("refresh_token")
        if not access_token or not refresh_token:
            flash("Google did not return a complete sign-in session.", "error")
            return clear_pkce_verifier_cookie(redirect(url_for("login")))
        try:
            auth_response = get_user_from_access_token(access_token)
            auth_user = auth_response_value(auth_response, "user")
            if not auth_user:
                raise ValueError("Supabase did not return a user for this sign-in.")
            expires_at = payload.get("expires_at")
            if not expires_at:
                expires_in = int(payload.get("expires_in") or 3600)
                expires_at = int(datetime.now(timezone.utc).timestamp()) + expires_in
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
        error_message = (
            request.args.get("error_description")
            or request.args.get("error")
        )
        flash(auth_error_message(RuntimeError(error_message)), "error")
        return clear_pkce_verifier_cookie(redirect(url_for("login")))
    code = request.args.get("code", "").strip()
    token_hash = request.args.get("token_hash", "").strip()
    if not code and not token_hash:
        return render_template("auth_callback.html")
    try:
        if code:
            auth_response = exchange_oauth_code(
                code,
                code_verifier=(
                    request.cookies.get("nv_pkce")
                    or session.get("pkce_code_verifier")
                ),
            )
            session.pop("google_oauth_pending", None)
        else:
            token_type = request.args.get("type", "email").strip().lower()
            if token_type not in {"email", "signup"}:
                flash("This confirmation link type is not supported.", "error")
                return clear_pkce_verifier_cookie(redirect(url_for("login")))
            auth_response = verify_email_token(token_hash, token_type)
        auth_user = auth_response_value(auth_response, "user")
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


@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    form_user_id = request.form.get("user_id", "").strip() if request.method == "POST" else ""
    form_email = request.form.get("email", "").strip().lower() if request.method == "POST" else ""
    continuation = None

    if request.method == "GET":
        if not session.get("user_id"):
            restore_auth_session_from_cookie()
        if not session.get("user_id"):
            identity = signed_identity_from_cookies()
            if identity:
                restore_pending_identity(
                    identity["user_id"],
                    identity["email"],
                    identity["full_name"],
                )

        profile_user_id = session.get("user_id")
        profile_email = str(session.get("email") or "").strip().lower()
        if profile_user_id and profile_email:
            try:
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

    if request.method == "POST":
        continuation = restore_onboarding_session(
            request.form.get("onboarding_session_token"),
            form_user_id,
            form_email,
        )

    if not has_pending_onboarding_session():
        if has_authenticated_session():
            return redirect(url_for("dashboard"))
        fallback_identity = (
            auth_identity_from_cookie()
            or signed_identity_from_cookies()
        )
        if fallback_identity:
            restore_pending_identity(
                fallback_identity["user_id"],
                fallback_identity["email"],
                fallback_identity["full_name"],
            )
        elif continuation:
            restore_pending_identity(
                continuation["user_id"],
                continuation["email"],
            )

    supabase_user_id = session.get("user_id")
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

    session.permanent = True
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
            user_id=supabase_user_id,
            email=email,
            onboarding_session_token=onboarding_session_token(
                supabase_user_id,
                email,
                auth_session_id,
            ),
        )

    try:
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
        full_name = request.form.get("full_name", "").strip()
        branch = request.form.get("branch", "").strip().upper()
        semester = parse_semester_number(request.form.get("semester"))
        section = request.form.get("section", "").strip()
        academic_year = academic_year_for_semester(semester) if semester else None
        valid_branches = {branch_info["code"] for branch_info in BRANCHES_DATA}
        if (
            not full_name
            or len(full_name) > 100
            or branch not in valid_branches
            or not semester
            or section not in SECTION_OPTIONS
        ):
            flash("Complete each field with a valid profile option.", "error")
            return render_template(
                "onboarding.html",
                branches=BRANCHES_DATA,
                semester_options=range(1, 9),
                section_options=SECTION_OPTIONS,
                full_name=full_name,
                user_id=supabase_user_id,
                email=email,
                onboarding_session_token=onboarding_session_token(
                    supabase_user_id,
                    email,
                    auth_session_id,
                ),
            ), 400

        profile = {
            "user_id": supabase_user_id,
            "email": email,
            "full_name": full_name,
            "branch": branch,
            "semester": semester,
            "academic_year": academic_year,
            "section": section,
            "onboarding_completed": True,
        }
        try:
            save_user_profile(profile)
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
                user_id=supabase_user_id,
                email=email,
                onboarding_session_token=onboarding_session_token(
                    supabase_user_id,
                    email,
                    auth_session_id,
                ),
            ), 503

        response = set_auth_session(
            redirect(url_for("dashboard")),
            supabase_user_id,
            email,
            user.full_name,
            normalize_community_branch(user.branch_code),
            semester=semester,
            section=section,
            onboarding_complete=True,
            local_user_id=user.id,
            role=user.role,
            academic_year=user.academic_year,
        )
        flash(f"Welcome to NoteVault, {user.full_name}!", "success")
        return response

    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    """Logout current user."""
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

@app.route("/dashboard")
@login_required
def dashboard():
    """User Dashboard."""
    try:
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not load the dashboard user")
        db.session.rollback()
        user = None

    if user is None and not (session.get("user_id") and session.get("email")):
        return redirect(url_for("login"))

    def user_value(name, default=None):
        if isinstance(user, dict):
            return user.get(name, default)
        return getattr(user, name, default) if user is not None else default

    branch_code = (
        user_value("branch_code")
        or user_value("branch")
        or session.get("branch")
        or ""
    )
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
        "points": user_value("points") or 0,
        "notes_count": user_value("notes_count") or 0,
    }

    recent_notes = []
    try:
        recent_note_records = (
            Note.query.filter_by(is_verified=True)
            .options(load_only(
                Note.id,
                Note.title,
                Note.uploader_role,
                Note.subject_code,
                Note.module_number,
                Note.page_count,
            ))
            .order_by(Note.created_at.desc())
            .limit(6)
            .all()
        )
    except Exception as exc:
        app.logger.exception(
            "Could not load recent dashboard notes (%s)",
            type(exc).__name__,
        )
        db.session.rollback()
        recent_note_records = []
    recent_note_records = list(recent_note_records or [])

    for note in recent_note_records:
        note_data = {
            "id": getattr(note, "id", None),
            "title": getattr(note, "title", "") or "",
            "uploader_role": getattr(note, "uploader_role", "student") or "student",
            "subject_code": getattr(note, "subject_code", "") or "",
            "module_number": getattr(note, "module_number", "") or "",
            "page_count": getattr(note, "page_count", 0) or 0,
        }
        try:
            note_data["average_rating"] = note.average_rating or 0
        except Exception as exc:
            app.logger.exception(
                "Could not load a dashboard note rating (%s)",
                type(exc).__name__,
            )
            db.session.rollback()
            note_data["average_rating"] = 0
        try:
            note_data["rating_count"] = note.rating_count or 0
        except Exception as exc:
            app.logger.exception(
                "Could not load a dashboard note rating count (%s)",
                type(exc).__name__,
            )
            db.session.rollback()
            note_data["rating_count"] = 0
        recent_notes.append(note_data)

    my_notes = []
    my_uploads_count = 0
    if user is not None and dashboard_user["id"] is not None:
        try:
            my_uploads_count = Note.query.filter_by(
                user_id=dashboard_user["id"]
            ).count()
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
            my_notes = []
    my_notes = list(my_notes or [])
    dashboard_user["notes_count"] = my_uploads_count

    try:
        top_contributors, contributor_error = contributor_data()
    except Exception as exc:
        app.logger.exception(
            "Could not load dashboard leaderboard (%s)",
            type(exc).__name__,
        )
        top_contributors = []
        contributor_error = "Top contributors are temporarily unavailable."

    syllabus_progress = {"completed": 0, "total": 0, "percent": 0}
    if user is not None and not isinstance(user, dict):
        try:
            syllabus_progress = syllabus_completion_for_user(user)
        except Exception as exc:
            app.logger.exception(
                "Could not load dashboard syllabus activity (%s)",
                type(exc).__name__,
            )
            db.session.rollback()

    return render_template(
        "dashboard.html",
        user=dashboard_user,
        recent_notes=recent_notes,
        my_notes=my_notes,
        my_uploads_count=my_uploads_count,
        top_contributors=top_contributors,
        contributor_error=contributor_error,
        syllabus_progress=syllabus_progress,
    )


def syllabus_completion_for_user(user):
    subjects_query = Subject.query
    if user.branch_code:
        subjects_query = subjects_query.filter_by(
            branch_code=curriculum_branch_code(user.branch_code)
        )
    subjects = subjects_query.all()
    total_modules = sum(subject.modules.count() for subject in subjects)
    if total_modules == 0:
        return {"completed": 0, "total": 0, "percent": 0}

    subject_codes = [subject.code for subject in subjects]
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


@app.route("/find-notes")
@app.route("/notes", endpoint="notes_catalog")
@login_required
def find_notes():
    """Search and filter the verified RRCE notes catalog."""
    try:
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Find Notes")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    selected_branch = normalize_branch(request.args.get("branch")) or ""
    selected_semester = semester_label(request.args.get("semester")) or ""
    subject_catalog = curriculum_subject_catalog()
    subject_choices = subject_choices_for(
        subject_catalog, selected_branch or None, selected_semester or None
    )
    selected_subject_code = request.args.get("subject_code", "").strip().upper()
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        selected_subject_code = ""
    selected_module = request.args.get("module_number", "").strip()
    if selected_module not in [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]:
        selected_module = ""
    selected_resource = normalize_resource_type(request.args.get("resource_type")) or ""
    keyword = request.args.get("q", "").strip()[:100]
    sort_by = request.args.get("sort", "").strip().lower()
    if sort_by not in ("newest", "upvotes"):
        sort_by = ""

    try:
        query = Note.query.filter_by(is_verified=True)
        if selected_branch:
            query = query.filter_by(branch=selected_branch)
        if selected_semester:
            query = query.filter_by(semester=selected_semester)
        if selected_subject_code:
            query = query.filter_by(subject_code=selected_subject_code)
        if selected_module:
            query = query.filter_by(module_number=selected_module)
        if selected_resource:
            query = query.filter_by(resource_type=selected_resource)
        if keyword:
            term = f"%{keyword}%"
            query = query.filter(
                or_(
                    Note.title.ilike(term),
                    Note.description.ilike(term),
                )
            )
        if sort_by == "upvotes":
            query = query.order_by(Note.upvotes.desc(), Note.created_at.desc())
        else:
            query = query.order_by(Note.created_at.desc())
        notes = query.options(load_only(
            Note.id,
            Note.title,
            Note.description,
            Note.resource_type,
            Note.upvotes,
            Note.subject_code,
            Note.module_number,
            Note.branch,
            Note.semester,
            Note.exam_year,
            Note.downloads,
        )).limit(50).all()
    except Exception:
        app.logger.exception("Could not load notes for Find Notes")
        db.session.rollback()
        notes = []

    my_upvotes = set()
    if notes and user:
        try:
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

    top_upvotes = {}
    try:
        for candidate in (
            Note.query.filter(Note.is_verified.is_(True), Note.upvotes > 0)
            .options(load_only(
                Note.id,
                Note.subject_code,
                Note.module_number,
                Note.upvotes,
            ))
            .order_by(Note.upvotes.desc(), Note.created_at.desc(), Note.id.asc())
            .limit(50)
            .all()
        ):
            top_upvotes.setdefault(
                (candidate.subject_code, candidate.module_number), candidate.id
            )
    except Exception:
        app.logger.exception("Could not load top-upvoted notes")
        db.session.rollback()

    return render_template(
        "find_notes.html",
        notes=notes,
        top_upvotes=top_upvotes,
        my_upvotes=my_upvotes,
        branch_options=BRANCH_OPTIONS,
        semester_options=SEMESTER_OPTIONS,
        subject_catalog=subject_catalog,
        subject_choices=subject_choices,
        resource_types=RESOURCE_TYPES,
        module_options=[f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"],
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        selected_subject_code=selected_subject_code,
        selected_module=selected_module,
        selected_resource=selected_resource,
        keyword=keyword,
        sort_by=sort_by,
    )


@app.route("/api/drive-upload-token", methods=["POST"])
@login_required
def drive_upload_token():
    if not get_current_user():
        return jsonify({"error": "Please sign in to upload a document."}), 401
    try:
        access_token, folder_id = google_drive_upload_configuration()
    except Exception:
        app.logger.exception("Could not prepare Google Drive upload credentials")
        return jsonify({"error": "Direct Google Drive upload is unavailable."}), 503
    response = jsonify({"access_token": access_token, "folder_id": folder_id})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload_note():
    """Validate and store a PDF or DOCX plus locally extracted plain text."""
    try:
        current_user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Upload")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    if not current_user:
        session.clear()
        return redirect(url_for("login"))

    request_data = None
    requested_id = request.args.get("request_id", type=int)
    if requested_id:
        request_data = db.session.get(NoteRequest, requested_id)
        if not request_data or request_data.status != "open":
            flash("That note request is no longer open.", "error")
            return redirect(url_for("note_requests"))

    subject_catalog = curriculum_subject_catalog()

    def render_upload_form():
        return render_template(
            "upload.html",
            user=current_user,
            branch_options=BRANCH_OPTIONS,
            semester_options=SEMESTER_OPTIONS,
            resource_types=RESOURCE_TYPES,
            module_options=[f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"],
            subject_catalog=subject_catalog,
            request_data=request_data,
        )

    if request.method == "POST":
        retry_after = consume_rate_limit("upload", request_client_ip(), 10, 60)
        if retry_after:
            flash("Too many uploads. Please wait a minute and try again.", "error")
            return render_upload_form(), 429, {
                "Retry-After": str(retry_after)
            }

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        branch_code = normalize_branch(request.form.get("branch"))
        semester_value = semester_label(request.form.get("semester"))
        semester_number = parse_semester_number(semester_value)
        subject_code = request.form.get("subject_code", "").strip().upper()
        module_value = request.form.get("module_number", "").strip()
        resource_type = normalize_resource_type(request.form.get("resource_type", "Study Notes"))
        exam_year = request.form.get("exam_year", "").strip()
        requested_id = request.form.get("request_id", type=int)
        if requested_id:
            request_data = db.session.get(NoteRequest, requested_id)

        if not all([title, branch_code, semester_value, resource_type]):
            flash("Please fill in all required academic selection fields.", "error")
            return render_upload_form()

        if len(title) > 200:
            flash("Note title must be 200 characters or fewer.", "error")
            return render_upload_form()

        allowed_subject_codes = {
            subject["code"]
            for subject in subject_choices_for(
                subject_catalog, branch_code, semester_value
            )
        }
        if subject_code not in allowed_subject_codes:
            flash("Select a subject from the chosen branch and semester.", "error")
            return render_upload_form()

        allowed_modules = [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]
        if module_value not in allowed_modules:
            flash("Select a valid module.", "error")
            return render_upload_form()

        if resource_type != "PYQ Paper":
            exam_year = None
        elif exam_year and exam_year not in {"2026", "2025", "2024", "2023", "2022"}:
            flash("Select a valid exam year.", "error")
            return render_upload_form()

        curriculum_branch = curriculum_branch_code(branch_code)
        subject = None
        if semester_number:
            for candidate in Subject.query.filter_by(
                branch_code=curriculum_branch, semester=semester_number
            ).all():
                if base_subject_code(candidate.code, candidate.branch_code) == subject_code:
                    subject = candidate
                    break
        if not subject:
            flash("The selected subject is unavailable in the curriculum.", "error")
            return render_upload_form()

        module = None
        if subject and module_value.startswith("Module "):
            module = Module.query.filter_by(
                subject_id=subject.id,
                module_number=int(module_value.split(" ", 1)[1]),
            ).first()

        if requested_id:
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

        drive_file_id = request.form.get("drive_file_id", "").strip()
        object_path = None
        remote_record_inserted = False
        if drive_file_id:
            if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", drive_file_id):
                flash("The Google Drive upload could not be verified.", "error")
                return render_upload_form(), 400
            try:
                file_size = request.form.get("file_size", type=int)
                if not file_size or file_size > MAX_FILE_SIZE_BYTES:
                    raise ValueError("The uploaded document exceeds the 50 MB limit.")
                metadata = verify_google_drive_file(drive_file_id, file_size)
                drive_urls = make_google_drive_file_public(drive_file_id)
                metadata.update(drive_urls)
                metadata["file_url"] = drive_urls["view_url"]
                metadata.update({
                    "file_hash": hashlib.sha256(drive_file_id.encode("utf-8")).hexdigest(),
                    "page_count": 0,
                    "extracted_text": "",
                })
                object_path = metadata["file_path"]
                file_url = metadata["view_url"]
                cached_content = {"summary_text": None, "flashcards_json": None}
            except Exception:
                app.logger.exception("Could not verify the uploaded Google Drive document")
                flash(
                    "The document uploaded to Google Drive could not be verified. "
                    "Please select it again and retry.",
                    "error",
                )
                return render_upload_form(), 400
        else:
            if "file" not in request.files:
                flash("Please select a PDF or DOCX file to upload.", "error")
                return render_upload_form()

            uploaded_file = request.files["file"]
            is_valid, error_msg, metadata = validate_upload_file(uploaded_file)
            if not is_valid:
                flash(error_msg, "error")
                return render_upload_form(), 400

            safe_original = secure_filename(metadata["original_filename"])
            if not safe_original:
                safe_original = (
                    f"note_{uuid.uuid4().hex}"
                    f"{os.path.splitext(metadata['original_filename'])[1].lower()}"
                )
            metadata["original_filename"] = safe_original
            uploaded_file.seek(0)
            file_bytes = uploaded_file.read()
            try:
                cached_content = find_cached_content(metadata["file_hash"])
                drive_metadata = upload_file(
                    file_bytes,
                    safe_original,
                    metadata["content_type"],
                )
                object_path = drive_metadata["file_path"]
                file_url = drive_metadata["view_url"]
            except Exception as error:
                app.logger.exception("Could not prepare uploaded document storage")
                flash(
                    "Could not prepare the document in Google Drive: "
                    f"{storage_error_reason(error)}. Please try again.",
                    "error",
                )
                return render_upload_form()

        safe_original = metadata["original_filename"]
        try:
            note = Note(
                title=title,
                description=description,
                module_id=module.id if module else None,
                user_id=current_user.id,
                uploader_role=current_user.role,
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
            )

            db.session.add(note)
            db.session.flush()
            insert_note_record(
                note,
                current_user,
                metadata["extracted_text"],
                cached_content,
            )
            remote_record_inserted = True
            if request_data:
                request_data.status = "fulfilled"
                request_data.fulfilled_note_id = note.id
            db.session.commit()
            log_note_activity("UPLOADED", note, current_user)

            flash("Document uploaded successfully!", "success")
            return redirect(url_for("view_note", note_id=note.id))
        except Exception:
            db.session.rollback()
            if remote_record_inserted:
                try:
                    remove_note_record(note.id)
                except Exception:
                    app.logger.exception("Could not remove a failed Supabase note record")
            if object_path and object_path.startswith("drive:"):
                try:
                    delete_google_drive_file(object_path.removeprefix("drive:"))
                except Exception:
                    app.logger.exception("Could not remove a failed Google Drive upload")
            elif object_path:
                try:
                    delete_pdf(object_path)
                except Exception:
                    app.logger.exception("Could not remove a failed Supabase upload")
            app.logger.exception("Upload processing error")
            flash(
                "Could not save the document. Its uploaded file was removed; please try again.",
                "error",
            )

    return render_upload_form()


@app.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    current_user = get_current_user()
    if not current_user:
        session.clear()
        return redirect(url_for("login"))

    note = db.get_or_404(Note, note_id)
    if note.user_id != current_user.id:
        flash("You can only delete your own notes.", "error")
        return redirect(url_for("dashboard"))

    remote_deactivated = False
    try:
        set_note_active(note.id, False)
        remote_deactivated = True
        log_note_activity("DELETED", note, current_user)
        for request_data in note.requests_fulfilled:
            request_data.fulfilled_note_id = None
        db.session.delete(note)
        db.session.commit()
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

    flash("Note deleted from website (logged in Supabase).", "success")
    return redirect(url_for("dashboard"))


# ==================================================
# 7. VIEWER, DOWNLOAD & RATINGS ROUTES
# ==================================================

@app.route("/notes/view/<int:note_id>")
@app.route("/notes/<int:note_id>/view")
@login_required
def view_note(note_id):
    """Split-screen PDF reader and the current user's private revision scratchpad."""
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    existing_rating = Rating.query.filter_by(note_id=note.id, user_id=user.id).first()
    scratchpad = PersonalNote.query.filter_by(user_id=user.id, note_id=note.id).first()
    has_upvoted = Upvote.query.filter_by(user_id=user.id, note_id=note.id).first() is not None
    try:
        pdf_url = resolve_note_pdf_url(note)
    except Exception:
        app.logger.exception("Could not create a document URL for note %s", note.id)
        flash("The document could not be opened from storage. Please try again later.", "error")
        pdf_url = ""

    return render_template(
        "note_detail.html",
        note=note,
        user_rating=existing_rating.score if existing_rating else 0,
        my_upvotes={note.id} if has_upvoted else set(),
        scratchpad_content=scratchpad.content if scratchpad else "",
        pdf_url=pdf_url,
    )


@app.route("/notes/preview/<int:note_id>")
@login_required
def preview_note_pdf(note_id):
    """Serve a stored document or a legacy local document."""
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    if note.file_path.startswith("drive:"):
        try:
            return drive_note_response(note)
        except Exception:
            app.logger.exception("Could not stream Google Drive note %s", note.id)
            abort(502)

    if note.file_path.startswith("notes/"):
        try:
            return redirect(resolve_note_pdf_url(note))
        except Exception:
            app.logger.exception("Could not create a preview URL for note %s", note.id)
            abort(503)

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
    if not os.path.isfile(full_path):
        abort(404)

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        note.file_path,
        mimetype=note.content_type,
        as_attachment=False,
    )


@app.route("/notes/download/<int:note_id>")
@login_required
def download_note(note_id):
    """Count and download a stored document."""
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    if note.file_path.startswith("drive:"):
        note.downloads += 1
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not count a note download")
            abort(500)
        try:
            return drive_note_response(note, as_attachment=True)
        except Exception:
            app.logger.exception("Could not download Google Drive note %s", note.id)
            abort(502)

    if note.file_path.startswith("notes/"):
        try:
            import requests

            response = requests.get(resolve_note_pdf_url(note), timeout=30)
            response.raise_for_status()
        except requests.RequestException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            reason = f"HTTP {status_code}" if status_code else type(exc).__name__
            app.logger.error("Could not download note %s from Supabase (%s).", note.id, reason)
            abort(502)
        pdf_content = response.content
    else:
        full_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
        if not os.path.isfile(full_path):
            abort(404)
        with open(full_path, "rb") as pdf_file:
            pdf_content = pdf_file.read()

    note.downloads += 1
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not count a note download")
        abort(500)

    if note.file_path.startswith("notes/"):
        return send_file(
            BytesIO(pdf_content),
            mimetype=note.content_type,
            as_attachment=True,
            download_name=note.original_filename,
        )

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        note.file_path,
        as_attachment=True,
        download_name=note.original_filename,
        mimetype=note.content_type,
    )


@app.route("/notes/<int:note_id>/upvote", methods=["POST"])
@login_required
def upvote_note(note_id):
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or not note.is_verified:
        return jsonify({"error": "Note not found."}), 404
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    upvote = Upvote.query.filter_by(user_id=user.id, note_id=note.id).first()
    if upvote:
        db.session.delete(upvote)
    else:
        db.session.add(Upvote(user_id=user.id, note_id=note.id))
    try:
        db.session.flush()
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


@app.route("/notes/<int:note_id>/scratchpad", methods=["POST"])
@login_required
def save_scratchpad(note_id):
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or not note.is_verified:
        return jsonify({"error": "Note not found."}), 404
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or request.form
    content = str(payload.get("content", ""))
    if len(content) > 50000:
        return jsonify({"error": "Scratchpad notes must be 50,000 characters or fewer."}), 400

    personal_note = PersonalNote.query.filter_by(user_id=user.id, note_id=note.id).first()
    if personal_note:
        personal_note.content = content
    else:
        personal_note = PersonalNote(user_id=user.id, note_id=note.id, content=content)
        db.session.add(personal_note)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save a personal scratchpad")
        return jsonify({"error": "Could not save your revision notes."}), 500
    return jsonify({"success": True, "saved_at": personal_note.updated_at.isoformat()})


def load_ai_note(note_id):
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        return None, None, (jsonify({"error": "Note not found."}), 404)

    try:
        record = get_note_record(note.id)
    except Exception:
        app.logger.exception("Could not load note %s from Supabase", note.id)
        return None, None, (
            jsonify({"error": "Could not load this document from Supabase."}),
            503,
        )
    if not record:
        return None, None, (
            jsonify({"error": "This document is not available in Supabase."}),
            404,
        )
    if not str(record.get("extracted_text") or "").strip():
        return None, None, (
            jsonify({"error": "This document has no extractable text."}),
            422,
        )
    return note, record, None


@app.route("/api/notes/<int:note_id>/summary", methods=["POST"])
@login_required
def api_note_summary(note_id):
    from services.ai_service import AIServiceUnavailable, generate_summary

    note, record, error_response = load_ai_note(note_id)
    if error_response:
        return error_response
    if record.get("summary_text"):
        return jsonify({"summary": record["summary_text"], "cached": True})
    try:
        summary = generate_summary(record["extracted_text"])
        update_cached_content(record["file_hash"], "summary_text", summary)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("Could not generate or cache a summary for note %s", note.id)
        return jsonify({"error": "Could not generate or save the summary."}), 502
    return jsonify({"summary": summary, "cached": False})


@app.route("/api/notes/<int:note_id>/flashcards", methods=["POST"])
@login_required
def api_note_flashcards(note_id):
    from services.ai_service import AIServiceUnavailable, generate_flashcards

    note, record, error_response = load_ai_note(note_id)
    if error_response:
        return error_response
    if record.get("flashcards_json"):
        flashcards = record["flashcards_json"]
        if isinstance(flashcards, str):
            try:
                flashcards = json.loads(flashcards)
            except json.JSONDecodeError:
                app.logger.exception("Stored flashcards for note %s are invalid JSON", note.id)
                return jsonify({"error": "Saved flashcards are invalid. Please retry."}), 500
        return jsonify({"flashcards": flashcards, "cached": True})
    try:
        flashcards = generate_flashcards(record["extracted_text"])
        update_cached_content(record["file_hash"], "flashcards_json", flashcards)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("Could not generate or cache flashcards for note %s", note.id)
        return jsonify({"error": "Could not generate or save flashcards."}), 502
    return jsonify({"flashcards": flashcards, "cached": False})


@app.route("/api/notes/<int:note_id>/ask", methods=["POST"])
@login_required
def api_note_ask(note_id):
    from services.ai_service import AIServiceUnavailable, answer_question

    note, record, error_response = load_ai_note(note_id)
    if error_response:
        return error_response
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "A JSON request body is required."}), 400
    question = payload.get("question")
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
    try:
        answer = answer_question(record["extracted_text"], question, history)
    except AIServiceUnavailable as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception:
        app.logger.exception("Could not answer a question about note %s", note.id)
        return jsonify({"error": "Could not answer that question right now."}), 502
    return jsonify({"answer": answer})


@app.route("/notes/rate/<int:note_id>", methods=["POST"])
@login_required
def rate_note(note_id):
    """Submit or update a 1-5 star rating for a note."""
    note = db.session.get(Note, note_id)
    if not note or not note.is_verified:
        return jsonify({"success": False, "error": "Note not found."}), 404

    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    json_body = request.get_json(silent=True) or {}
    raw_score = request.form.get("score") if "score" in request.form else json_body.get("score")

    if raw_score is None or str(raw_score).strip() == "":
        return jsonify({"success": False, "error": "Rating score is required."}), 400

    try:
        score = int(raw_score)
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid score value."}), 400

    if not (1 <= score <= 5):
        return jsonify({"success": False, "error": "Score must be between 1 and 5."}), 400

    if note.user_id == user.id:
        return jsonify({"success": False, "error": "You cannot rate your own uploaded notes."}), 400

    rating = Rating.query.filter_by(note_id=note.id, user_id=user.id).first()
    if rating:
        rating.score = score
    else:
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

@app.route("/syllabus")
def syllabus():
    """Browse curriculum and track per-user module completion."""
    try:
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Syllabus")
        db.session.rollback()
        user = None

    selected_branch = normalize_branch(request.args.get("branch")) or ""
    selected_semester_number = (
        parse_semester_number(request.args.get("semester"))
        if selected_branch else None
    )
    selected_semester = (
        f"Sem {selected_semester_number}" if selected_semester_number else ""
    )
    subject_catalog = curriculum_subject_catalog()
    subject_choices = (
        subject_choices_for(subject_catalog, selected_branch, selected_semester)
        if selected_branch and selected_semester else []
    )
    selected_subject_code = request.args.get("subject_code", "").strip().upper()
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        selected_subject_code = ""

    selection_complete = bool(
        selected_branch and selected_semester_number and selected_subject_code
    )
    subjects = []
    modules_by_subject = {}
    syllabus_details_by_subject = {}
    if selection_complete:
        try:
            subjects = Subject.query.filter_by(
                branch_code=curriculum_branch_code(selected_branch),
                semester=selected_semester_number,
            ).order_by(Subject.code).all()
            subjects = [
                subject for subject in subjects
                if base_subject_code(subject.code, subject.branch_code)
                == selected_subject_code
            ]
            for subject in subjects:
                modules_by_subject[subject.id] = subject.modules.all()
                syllabus_details_by_subject[subject.id] = subject.syllabus_detail
        except Exception:
            app.logger.exception("Could not load Syllabus subjects")
            db.session.rollback()
            subjects = []
            modules_by_subject = {}
            syllabus_details_by_subject = {}

    progress_by_subject = {}
    subject_code_display = {
        subject.id: base_subject_code(subject.code, subject.branch_code)
        for subject in subjects
    }
    completed_modules = set()
    if user:
        try:
            progress_rows = SyllabusProgress.query.filter_by(user_id=user.id).all()
            completed_modules = {
                (row.subject_code, row.module_number)
                for row in progress_rows
                if row.completed
            }
            for subject in subjects:
                subject_progress = [
                    (subject.code, f"Module {module.module_number}")
                    in completed_modules
                    for module in modules_by_subject.get(subject.id, [])
                ]
                progress_by_subject[subject.id] = {
                    "completed": sum(subject_progress),
                    "total": len(subject_progress),
                    "percent": round(
                        sum(subject_progress) * 100 / len(subject_progress)
                    )
                    if subject_progress else 0,
                }
        except Exception:
            app.logger.exception("Could not load Syllabus progress")
            db.session.rollback()
            completed_modules = set()
            progress_by_subject = {}

    cacheable = (
        not has_authenticated_session()
        and not session.get("_flashes")
        and not user
    )
    response = app.make_response(render_template(
        "syllabus.html",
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
        progress_by_subject=progress_by_subject,
    ))
    if cacheable:
        response.headers["Cache-Control"] = (
            "public, s-maxage=120, stale-while-revalidate=600"
        )
    else:
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/syllabus/toggle", methods=["POST"])
@login_required
def toggle_syllabus_progress():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    payload = request.get_json(silent=True) or request.form
    subject_code = str(payload.get("subject_code", "")).strip().upper()
    module_number = str(payload.get("module_number", "")).strip()
    subject = Subject.query.filter_by(code=subject_code).first()
    match = re.fullmatch(r"Module ([1-5])", module_number)
    if not subject or not match:
        return jsonify({"error": "Choose a valid syllabus subject and module."}), 400
    if not Module.query.filter_by(
        subject_id=subject.id, module_number=int(match.group(1))
    ).first():
        return jsonify({"error": "This module is not present in the selected syllabus."}), 400

    raw_completed = payload.get("completed")
    if isinstance(raw_completed, bool):
        completed = raw_completed
    elif raw_completed is None:
        completed = None
    else:
        completed = str(raw_completed).strip().lower() in ("1", "true", "yes", "on")

    progress = SyllabusProgress.query.filter_by(
        user_id=user.id,
        subject_code=subject.code,
        module_number=module_number,
    ).first()
    if progress is None:
        progress = SyllabusProgress(
            user_id=user.id,
            subject_code=subject.code,
            module_number=module_number,
            completed=bool(completed),
        )
        db.session.add(progress)
    else:
        progress.completed = not progress.completed if completed is None else completed

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Could not save syllabus progress")
        return jsonify({"error": "Could not save syllabus progress."}), 500
    return jsonify({"success": True, "completed": progress.completed})


@app.route("/requests", methods=["GET", "POST"])
@login_required
def note_requests():
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    subject_catalog = curriculum_subject_catalog()
    user_branch = "CV" if user.branch_code == "CE" else user.branch_code
    selected_branch = (
        normalize_branch(request.args.get("branch"))
        or normalize_branch(user_branch)
        or BRANCH_OPTIONS[0]
    )
    selected_semester = (
        semester_label(request.args.get("semester"))
        or semester_label(user.semester)
        or SEMESTER_OPTIONS[0]
    )
    selected_subject_code = request.args.get("subject_code", "").strip().upper()
    subject_choices = subject_choices_for(
        subject_catalog, selected_branch, selected_semester
    )
    if selected_subject_code not in {subject["code"] for subject in subject_choices}:
        selected_subject_code = ""

    if request.method == "POST":
        subject_code = request.form.get("subject_code", "").strip().upper()
        module_number = request.form.get("module_number", "").strip()
        branch = normalize_branch(request.form.get("branch"))
        semester = semester_label(request.form.get("semester"))
        resource_type = request.form.get("resource_type", "").strip()
        description = request.form.get("description", "").strip()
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

        title = f"{resource_type} - {subject_code} - {module_number}"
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
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not create a note request")
            flash("Could not post your request. Please try again.", "error")
        else:
            flash("Your note request was posted.", "success")
        return redirect(url_for("note_requests"))

    open_requests = (
        NoteRequest.query.filter_by(status="open")
        .order_by(NoteRequest.created_at.desc())
        .limit(100)
        .all()
    )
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


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """User profile and contribution history."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "POST":
        if user.academic_year:
            flash("Your academic year has already been saved.", "error")
            return redirect(url_for("profile"))
        academic_year = request.form.get("academic_year", "").strip()
        if academic_year not in ACADEMIC_YEAR_OPTIONS:
            flash("Choose a valid academic year.", "error")
            return redirect(url_for("profile"))
        profile_user = db.session.get(User, user.id)
        if not profile_user:
            flash("Your account could not be loaded. Please sign in again.", "error")
            return redirect(url_for("login"))
        if profile_user.academic_year:
            session["academic_year"] = profile_user.academic_year
            flash("Your academic year has already been saved.", "error")
            return redirect(url_for("profile"))
        profile_user.academic_year = academic_year
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not save the user's academic year")
            flash("Could not save your academic year. Please try again.", "error")
            return redirect(url_for("profile"))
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
        )
        flash("Your academic year has been saved.", "success")
        return response

    my_notes = Note.query.filter_by(user_id=user.id).order_by(Note.created_at.desc()).all()
    return render_template(
        "profile.html",
        user=user,
        notes=my_notes,
        academic_year_options=ACADEMIC_YEAR_OPTIONS,
    )


def community_branch_for_user(user):
    branch_code = (
        normalize_community_branch(user.branch_code)
        or normalize_community_branch(session.get("branch"))
    )
    if branch_code:
        session["branch"] = branch_code
    return branch_code


def community_rate_limit_response(user, publishing=False):
    limits = [
        ("community-actions", 60, 3600, "Too many community actions. Try again later.")
    ]
    if publishing:
        limits.append(
            ("community-publish", 15, 3600, "You have reached the hourly post limit.")
        )
    for scope, limit, window, message in limits:
        retry_after = consume_rate_limit(scope, user.id, limit, window)
        if retry_after:
            return message, 429, {"Retry-After": str(retry_after)}
    return None


@app.route("/community")
@login_required
def community():
    """Render the authenticated user's locked branch community feed."""
    try:
        user = get_current_user()
    except Exception:
        app.logger.exception("Could not restore the user session for Community")
        db.session.rollback()
        return "Your session could not be verified. Please try again.", 503
    if not user:
        session.clear()
        return redirect(url_for("login"))
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))

    try:
        posts = (
            CommunityPost.query.filter_by(branch_code=branch_code)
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
                    User.id, User.full_name, User.semester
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
                .load_only(User.id, User.full_name, User.semester),
                selectinload(CommunityPost.likes).load_only(
                    CommunityLike.id, CommunityLike.post_id, CommunityLike.user_id
                ),
            )
            .order_by(CommunityPost.created_at.desc())
            .limit(50)
            .all()
        )
    except Exception:
        app.logger.exception("Could not load Community posts")
        db.session.rollback()
        posts = []

    liked_post_ids = set()
    if posts:
        try:
            liked_post_ids = {
                like.post_id
                for like in CommunityLike.query.join(
                    CommunityPost, CommunityLike.post_id == CommunityPost.id
                )
                .filter(
                    CommunityLike.user_id == user.id,
                    CommunityPost.branch_code == branch_code,
                    CommunityPost.id.in_([post.id for post in posts]),
                )
                .all()
            }
        except Exception:
            app.logger.exception("Could not load the user's Community likes")
            db.session.rollback()

    try:
        for post in posts:
            post.image_url = (
                create_community_image_url(post.image_path) if post.image_path else None
            )
    except Exception:
        app.logger.exception("Could not load a Community image from Supabase Storage")
        return "Community images are temporarily unavailable. Please try again.", 503

    return render_template(
        "community.html",
        posts=posts,
        liked_post_ids=liked_post_ids,
        current_branch=branch_code,
        active_tab="latest" if request.args.get("tab") == "latest" else "home",
        max_content_length=MAX_CONTENT_LENGTH,
    )


@app.route("/community/posts", methods=["POST"])
@login_required
def community_create_post():
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to post.", 401
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))
    rate_limited = community_rate_limit_response(user, publishing=True)
    if rate_limited:
        return rate_limited

    content = request.form.get("content", "")
    moderation_error = validate_community_content(
        content, user_id=user.id, check_post_rate=True
    )
    if moderation_error:
        return moderation_error, 400

    image = request.files.get("image")
    image_bytes = None
    image_extension = None
    image_content_type = None
    if image and image.filename:
        image_extension = os.path.splitext(secure_filename(image.filename))[1].lower()
        image_types = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }
        image_content_type = image_types.get(image_extension)
        image_bytes = image.read()
        if not image_content_type or len(image_bytes) > 5 * 1024 * 1024:
            return "Choose a PNG, JPG, or WEBP image up to 5 MB.", 400

    image_path = None
    if image_bytes is not None:
        try:
            image_path = upload_community_image(
                image_bytes, image_extension, image_content_type
            )
        except ValueError as error:
            return str(error), 400
        except Exception:
            app.logger.exception("Could not upload a Community image")
            return "The image could not be uploaded. Please try again.", 503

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
                app.logger.exception("Could not clean up an unreferenced Community image")
        app.logger.exception("Could not save a Community post")
        return "Your post could not be saved. Please try again.", 500
    return redirect(url_for("community"))


@app.route("/community/posts/<int:post_id>/replies", methods=["POST"])
@login_required
def community_create_reply(post_id):
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to reply.", 401
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))
    rate_limited = community_rate_limit_response(user, publishing=True)
    if rate_limited:
        return rate_limited

    post = CommunityPost.query.filter_by(
        id=post_id, branch_code=branch_code
    ).first()
    if not post:
        return "That post could not be found.", 404
    content = request.form.get("content", "")
    moderation_error = validate_community_content(content)
    if moderation_error:
        return moderation_error, 400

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


@app.route("/community/posts/<int:post_id>/like", methods=["POST"])
@login_required
def community_toggle_like(post_id):
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to react.", 401
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))
    rate_limited = community_rate_limit_response(user)
    if rate_limited:
        return rate_limited

    post = CommunityPost.query.filter_by(
        id=post_id, branch_code=branch_code
    ).first()
    if not post:
        return "That post could not be found.", 404
    like = CommunityLike.query.filter_by(post_id=post.id, user_id=user.id).first()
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
        count = CommunityLike.query.filter_by(post_id=post.id).count()
        return jsonify({"liked": liked, "count": count})
    return redirect(url_for("community", _anchor=f"post-{post.id}"))


@app.route("/community/posts/<int:post_id>/delete", methods=["POST"])
@login_required
def community_delete_post(post_id):
    user = get_current_user()
    if not user:
        session.clear()
        return "Please log in to delete a post.", 401
    branch_code = community_branch_for_user(user)
    if not branch_code:
        return redirect(url_for("onboarding"))
    rate_limited = community_rate_limit_response(user)
    if rate_limited:
        return rate_limited
    post = CommunityPost.query.filter_by(
        id=post_id, branch_code=branch_code
    ).first()
    if not post:
        return "That post could not be found.", 404
    if post.user_id != user.id:
        return "You can only delete your own posts.", 403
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
    return redirect(url_for("community"))


# ==================================================
# 9. CURRICULUM & NOTES REST APIs
# ==================================================

@app.route("/api/curriculum/branches")
def api_branches():
    """Return all active branches."""
    branches = Branch.query.filter_by(is_active=True).all()
    return jsonify([
        {**branch.to_dict(), "code": "CV" if branch.code == "CE" else branch.code}
        for branch in branches
    ])


@app.route("/api/curriculum/subjects")
def api_subjects():
    """Return subjects for a given branch and semester."""
    branch = curriculum_branch_code(normalize_branch(request.args.get("branch")) or "")
    semester = parse_semester_number(request.args.get("semester"))

    if not branch or not semester:
        return jsonify({"error": "branch and semester are required"}), 400

    subjects = (
        Subject.query.filter_by(branch_code=branch, semester=semester)
        .order_by(Subject.code)
        .all()
    )
    return jsonify([s.to_dict() for s in subjects])


@app.route("/api/curriculum/modules")
def api_modules():
    """Return the 5 modules for a given subject."""
    subject_id = request.args.get("subject_id", type=int)
    if not subject_id:
        return jsonify({"error": "subject_id is required"}), 400

    modules = (
        Module.query.filter_by(subject_id=subject_id)
        .order_by(Module.module_number)
        .all()
    )
    return jsonify([m.to_dict() for m in modules])


@app.route("/api/notes")
def api_notes():
    """Return verified notes for a curriculum module or metadata filters."""
    module_id = request.args.get("module_id", type=int)
    query = Note.query.filter_by(is_verified=True)
    if module_id:
        module = db.session.get(Module, module_id)
        if not module:
            return jsonify([])
        subject_code = base_subject_code(module.subject.code, module.subject.branch_code)
        full_syllabus_filter = (
            (Note.subject_code == subject_code)
            & (Note.branch == ("CV" if module.subject.branch_code == "CE" else module.subject.branch_code))
            & (Note.semester == f"Sem {module.subject.semester}")
            & (Note.module_number == "Full Syllabus")
        )
        query = query.filter(or_(Note.module_id == module_id, full_syllabus_filter))
    else:
        branch = normalize_branch(request.args.get("branch"))
        semester = semester_label(request.args.get("semester"))
        module_number = request.args.get("module_number", "").strip()
        resource_type = normalize_resource_type(request.args.get("resource_type"))
        keyword = request.args.get("q", "").strip()[:100]
        if branch:
            query = query.filter_by(branch=branch)
        if semester:
            query = query.filter_by(semester=semester)
        if module_number:
            query = query.filter_by(module_number=module_number)
        if resource_type:
            query = query.filter_by(resource_type=resource_type)
        if keyword:
            term = f"%{keyword}%"
            query = query.filter(
                or_(Note.title.ilike(term), Note.description.ilike(term), Note.subject_code.ilike(term))
            )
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
