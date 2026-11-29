"""
NoteVault — Academic Notes Sharing Platform (RRCE)
Flask application for academic resources, syllabus tracking, and community contributions.
"""

import hashlib
import os
import re
import sqlite3
import uuid
from datetime import timedelta
from functools import wraps
from io import BytesIO

import pymupdf as fitz
import requests
from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError
from sqlalchemy import or_

from curriculum import seed_curriculum_data
from models import (
    Branch,
    Module,
    Note,
    NoteRequest,
    PersonalNote,
    Rating,
    Subject,
    SyllabusDetail,
    SyllabusProgress,
    Upvote,
    User,
    db,
)
from services.ai_service import StudyGuideUnavailable, generate_study_guide
from services.storage_service import create_pdf_url, delete_pdf, upload_pdf

# ==================================================
# 1. APPLICATION SETUP & CONFIGURATION
# ==================================================

load_dotenv()
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "notes")
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB max PDF limit
SEMESTER_OPTIONS = [f"Sem {number}" for number in range(1, 9)]
BRANCH_OPTIONS = ("CSE", "ISE", "ECE", "AIML", "ME", "CV", "EEE")
RESOURCE_TYPES = ("Study Notes", "PYQ Paper", "Lab Manual")

os.makedirs(INSTANCE_DIR, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("NOTEVAULT_SECRET_KEY", "notevault-dev-secret-key-rrce-2026"),
    SQLALCHEMY_DATABASE_URI=f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}",
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    UPLOAD_FOLDER=UPLOAD_FOLDER,
    MAX_CONTENT_LENGTH=MAX_FILE_SIZE_BYTES,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
)

db.init_app(app)


# ==================================================
# 2. DATABASE INITIALIZATION & AUTO-SEED
# ==================================================


def migrate_existing_schema():
    """Upgrade the existing SQLite database without dropping user data."""
    database_path = os.path.join(INSTANCE_DIR, "notevault.db")
    with sqlite3.connect(database_path, timeout=30) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("BEGIN IMMEDIATE")
        try:
            user_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "points" not in user_columns:
                connection.execute(
                    "ALTER TABLE users ADD COLUMN points INTEGER NOT NULL DEFAULT 0"
                )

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
                "upvotes": "0",
                "downloads": "0",
            }
            destination_columns = (
                "id", "title", "description", "module_id", "user_id", "uploader_role",
                "semester", "branch", "subject_code", "module_number", "resource_type",
                "exam_year", "file_path", "file_url", "original_filename", "file_size",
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

def validate_pdf_file(file_storage, check_duplicate=True):
    """
    Validate an uploaded PDF file:
    - Extension (.pdf) and non-empty size <= 25 MB
    - PDF magic header (%PDF-)
    - SHA-256 duplicate check
    - PyMuPDF structural check (unencrypted, >= 1 readable page)
    Returns: (is_valid, error_message, metadata_dict)
    """
    if not file_storage or not file_storage.filename:
        return False, "No file was selected for upload.", None

    filename = file_storage.filename.strip()
    _, ext = os.path.splitext(filename)
    if ext.lower() != ".pdf":
        return False, "Invalid file format. Only PDF documents (.pdf) are permitted.", None

    file_bytes = file_storage.read()
    file_size = len(file_bytes)
    file_storage.seek(0)

    if file_size == 0:
        return False, "The selected file is empty (0 bytes).", None

    if file_size > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        return False, f"File exceeds the maximum allowed size of {max_mb} MB.", None

    if b"%PDF-" not in file_bytes[:1024]:
        return False, "Invalid file signature. The uploaded file is not a valid PDF document.", None

    sha256_hash = hashlib.sha256(file_bytes).hexdigest()

    if check_duplicate:
        existing = Note.query.filter_by(file_hash=sha256_hash).first()
        if existing:
            return (
                False,
                f"Duplicate document detected! This identical PDF has already been uploaded "
                f"under the title '{existing.title}'.",
                None,
            )

    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return False, f"PDF verification failed: The file is corrupted or unreadable ({exc}).", None

    try:
        if doc.is_encrypted:
            return False, "Password-protected or encrypted PDFs cannot be uploaded.", None

        page_count = doc.page_count
        if page_count < 1:
            return False, "The PDF file contains no pages.", None

        try:
            page = doc.load_page(0)
            _ = page.get_text("text")[:200]
        except Exception:
            return False, "The PDF structure is damaged and could not be rendered.", None

        return True, None, {
            "page_count": page_count,
            "file_size": file_size,
            "file_hash": sha256_hash,
            "original_filename": filename,
        }
    except Exception as exc:
        return False, f"Error validating PDF contents: {exc}", None
    finally:
        if not doc.is_closed:
            doc.close()


# ==================================================
# 4. AUTHENTICATION & HELPERS
# ==================================================

def get_current_user():
    """Retrieve the currently logged-in user instance, if any."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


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


def upload_subject_catalog():
    """Build the upload dropdown catalog from the seeded RRCE curriculum."""
    catalog = {branch: {} for branch in BRANCH_OPTIONS}
    subjects = Subject.query.order_by(Subject.semester, Subject.code).all()
    for branch in BRANCH_OPTIONS:
        curriculum_branch = curriculum_branch_code(branch)
        for subject in subjects:
            if subject.branch_code != curriculum_branch:
                continue
            semester = f"Sem {subject.semester}"
            subject_code = base_subject_code(subject.code, subject.branch_code)
            choices = catalog[branch].setdefault(semester, [])
            if not any(choice["code"] == subject_code for choice in choices):
                choices.append({"code": subject_code, "name": subject.name})
    return catalog


def normalize_resource_type(raw_value):
    value = str(raw_value or "").strip()
    legacy_map = {
        "notes": "Study Notes",
        "pyq": "PYQ Paper",
        "important_questions": "Study Notes",
    }
    value = legacy_map.get(value.lower(), value)
    return value if value in RESOURCE_TYPES else None


def resolve_note_pdf_url(note):
    if note.file_path.startswith("notes/"):
        signed_url = create_pdf_url(note.file_path)
        if note.file_url != signed_url:
            note.file_url = signed_url
            db.session.commit()
        return signed_url
    return url_for("preview_note_pdf", note_id=note.id, _external=True)


def read_note_pdf_bytes(note):
    if note.file_path.startswith("notes/"):
        response = requests.get(resolve_note_pdf_url(note), timeout=20)
        response.raise_for_status()
        if len(response.content) > MAX_FILE_SIZE_BYTES:
            raise ValueError("The PDF exceeds the supported size limit.")
        return response.content

    local_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
    if not os.path.isfile(local_path):
        raise FileNotFoundError("The stored PDF could not be found.")
    with open(local_path, "rb") as pdf_file:
        return pdf_file.read()


def login_required(f):
    """Enforce authentication on protected routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function


@app.context_processor
def inject_user_context():
    """Make current_user and is_authenticated available across all templates."""
    user = get_current_user()
    return {
        "current_user": user,
        "is_authenticated": user is not None,
    }


# ==================================================
# 5. PUBLIC & AUTHENTICATION ROUTES
# ==================================================

@app.route("/")
def home():
    """Landing page."""
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Student and Teacher Registration."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    branches = Branch.query.filter_by(is_active=True).all()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        branch_code = request.form.get("branch", "").strip().upper()
        semester_str = request.form.get("semester", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "student").strip().lower()

        if not all([full_name, email, branch_code, semester_str, password, confirm_password]):
            flash("Please complete all required fields.", "error")
            return render_template("register.html", branches=branches)

        if len(full_name) > 100 or len(email) > 120:
            flash("Name or email is too long.", "error")
            return render_template("register.html", branches=branches)

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid email address.", "error")
            return render_template("register.html", branches=branches)

        if not db.session.get(Branch, branch_code):
            flash("Please select a valid engineering branch.", "error")
            return render_template("register.html", branches=branches)

        if not semester_str.isdigit() or not (1 <= int(semester_str) <= 8):
            flash("Please select a valid semester (1 to 8).", "error")
            return render_template("register.html", branches=branches)

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("register.html", branches=branches)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html", branches=branches)

        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please login.", "error")
            return redirect(url_for("login"))

        new_user = User(
            full_name=full_name,
            email=email,
            password_hash=generate_password_hash(password),
            role="teacher" if role == "teacher" else "student",
            branch_code=branch_code,
            semester=int(semester_str),
        )

        try:
            db.session.add(new_user)
            db.session.commit()

            session.clear()
            session["user_id"] = new_user.id
            session["user_name"] = new_user.full_name
            session["user_role"] = new_user.role
            session["branch_code"] = new_user.branch_code
            session["semester"] = new_user.semester
            session.permanent = True

            flash("Registration successful! Welcome to NoteVault.", "success")
            return redirect(url_for("dashboard"))
        except Exception:
            db.session.rollback()
            app.logger.exception("User registration failed")
            flash("Could not complete registration. Please try again.", "error")

    return render_template("register.html", branches=branches)


@app.route("/login", methods=["GET", "POST"])
def login():
    """User Login."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Enter your email and password.", "error")
            return render_template("login.html")

        user = User.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password_hash, password):
            flash("Invalid email or password. Please try again.", "error")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user.id
        session["user_name"] = user.full_name
        session["user_role"] = user.role
        session["branch_code"] = user.branch_code
        session["semester"] = user.semester
        session.permanent = True

        next_page = request.args.get("next")
        if next_page and next_page.startswith("/") and not next_page.startswith("//"):
            return redirect(next_page)

        flash(f"Welcome back, {user.full_name}!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    """Logout current user."""
    session.clear()
    flash("You have logged out successfully.", "success")
    return redirect(url_for("home"))


# ==================================================
# 6. DASHBOARD, FIND NOTES & UPLOAD ROUTES
# ==================================================

@app.route("/dashboard")
@login_required
def dashboard():
    """User Dashboard."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    recent_notes = (
        Note.query.filter_by(is_verified=True)
        .order_by(Note.created_at.desc())
        .limit(6)
        .all()
    )
    my_uploads_count = Note.query.filter_by(user_id=user.id).count()
    leaderboard = User.query.order_by(User.points.desc(), User.full_name.asc()).limit(5).all()
    syllabus_progress = syllabus_completion_for_user(user)

    return render_template(
        "dashboard.html",
        user=user,
        recent_notes=recent_notes,
        my_uploads_count=my_uploads_count,
        leaderboard=leaderboard,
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
@login_required
def find_notes():
    """Search and filter the verified RRCE notes catalog."""
    user = get_current_user()
    selected_branch = normalize_branch(request.args.get("branch")) or ""
    selected_semester = semester_label(request.args.get("semester")) or ""
    selected_module = request.args.get("module_number", "").strip()
    if selected_module not in [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]:
        selected_module = ""
    selected_resource = normalize_resource_type(request.args.get("resource_type")) or ""
    keyword = request.args.get("q", "").strip()[:100]
    sort_by = request.args.get("sort", "newest").strip().lower()
    if sort_by not in ("newest", "upvotes"):
        sort_by = "newest"

    query = Note.query.filter_by(is_verified=True)
    if selected_branch:
        query = query.filter_by(branch=selected_branch)
    if selected_semester:
        query = query.filter_by(semester=selected_semester)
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
                Note.subject_code.ilike(term),
            )
        )
    if sort_by == "upvotes":
        query = query.order_by(Note.upvotes.desc(), Note.created_at.desc())
    else:
        query = query.order_by(Note.created_at.desc())

    notes = query.limit(200).all()
    my_upvotes = set()
    if notes and user:
        my_upvotes = {
            row.note_id
            for row in Upvote.query.filter(
                Upvote.user_id == user.id,
                Upvote.note_id.in_([note.id for note in notes]),
            ).all()
        }
    top_upvotes = {}
    for candidate in (
        Note.query.filter(Note.is_verified.is_(True), Note.upvotes > 0)
        .order_by(Note.upvotes.desc(), Note.created_at.desc(), Note.id.asc())
        .all()
    ):
        top_upvotes.setdefault(
            (candidate.subject_code, candidate.module_number), candidate.id
        )

    return render_template(
        "find_notes.html",
        notes=notes,
        top_upvotes=top_upvotes,
        my_upvotes=my_upvotes,
        branch_options=BRANCH_OPTIONS,
        semester_options=SEMESTER_OPTIONS,
        resource_types=RESOURCE_TYPES,
        module_options=[f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"],
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        selected_module=selected_module,
        selected_resource=selected_resource,
        keyword=keyword,
        sort_by=sort_by,
    )


@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload_note():
    """Validate metadata and upload a PDF directly to Supabase Storage."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    request_data = None
    requested_id = request.args.get("request_id", type=int)
    if requested_id:
        request_data = db.session.get(NoteRequest, requested_id)
        if not request_data or request_data.status != "open":
            flash("That note request is no longer open.", "error")
            return redirect(url_for("note_requests"))

    subject_catalog = upload_subject_catalog()

    def render_upload_form():
        return render_template(
            "upload.html",
            user=user,
            branch_options=BRANCH_OPTIONS,
            semester_options=SEMESTER_OPTIONS,
            resource_types=RESOURCE_TYPES,
            module_options=[f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"],
            subject_catalog=subject_catalog,
            request_data=request_data,
        )

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        branch_code = normalize_branch(request.form.get("branch"))
        semester_value = semester_label(request.form.get("semester"))
        semester_number = parse_semester_number(semester_value)
        subject_code = request.form.get("subject_code", "").strip().upper()
        if subject_code == "__custom__":
            subject_code = request.form.get("custom_subject_code", "").strip().upper()
        subject_id_str = request.form.get("subject_id", "").strip()
        module_id_str = request.form.get("module_id", "").strip()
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

        if not subject_code:
            try:
                legacy_subject_id = int(subject_id_str)
                legacy_subject = db.session.get(Subject, legacy_subject_id)
            except (TypeError, ValueError):
                legacy_subject = None
            if legacy_subject:
                subject_code = base_subject_code(legacy_subject.code, legacy_subject.branch_code)
                try:
                    legacy_module_id = int(module_id_str)
                    legacy_module = Module.query.filter_by(
                        id=legacy_module_id, subject_id=legacy_subject.id
                    ).first()
                except (TypeError, ValueError):
                    legacy_module = None
                if legacy_module:
                    module_value = f"Module {legacy_module.module_number}"

        if not subject_code or len(subject_code) > 20:
            flash("Enter a valid subject code.", "error")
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

        if "file" not in request.files:
            flash("Please select a PDF file to upload.", "error")
            return render_upload_form()

        pdf_file = request.files["file"]

        is_valid, error_msg, metadata = validate_pdf_file(pdf_file, check_duplicate=True)
        if not is_valid:
            flash(error_msg, "error")
            return render_upload_form()

        safe_original = secure_filename(metadata["original_filename"])
        if not safe_original:
            safe_original = f"note_{uuid.uuid4().hex}.pdf"
        elif not safe_original.lower().endswith(".pdf"):
            safe_original = f"{safe_original}.pdf"

        object_path = None
        try:
            pdf_file.seek(0)
            object_path, file_url = upload_pdf(pdf_file.read())

            new_note = Note(
                title=title,
                description=description,
                module_id=module.id if module else None,
                user_id=user.id,
                uploader_role=user.role,
                semester=semester_value,
                branch=branch_code,
                subject_code=subject_code,
                module_number=module_value,
                resource_type=resource_type,
                exam_year=exam_year,
                file_path=object_path,
                file_url=file_url,
                original_filename=safe_original,
                file_size=metadata["file_size"],
                file_hash=metadata["file_hash"],
                page_count=metadata["page_count"],
                is_verified=True,
            )

            db.session.add(new_note)
            db.session.flush()
            user.points += 50
            if request_data:
                request_data.status = "fulfilled"
                request_data.fulfilled_note_id = new_note.id
                user.points += 100
            db.session.commit()

            flash("Note uploaded successfully and verified!", "success")
            return redirect(url_for("view_note", note_id=new_note.id))
        except Exception:
            db.session.rollback()
            if object_path:
                try:
                    delete_pdf(object_path)
                except Exception:
                    app.logger.exception("Could not remove a failed Supabase upload")
            app.logger.exception("Upload processing error")
            flash("Could not upload the PDF to storage. Please check the Supabase configuration and try again.", "error")

    return render_upload_form()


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
        app.logger.exception("Could not create a PDF URL for note %s", note.id)
        flash("The PDF could not be opened from storage. Please try again later.", "error")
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
    """Redirect to a signed Supabase URL or serve a legacy local PDF."""
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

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
        mimetype="application/pdf",
        as_attachment=False,
    )


@app.route("/notes/download/<int:note_id>")
@login_required
def download_note(note_id):
    """Count and download the PDF from Supabase or legacy local storage."""
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        abort(404)

    if note.file_path.startswith("notes/"):
        try:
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
            mimetype="application/pdf",
            as_attachment=True,
            download_name=note.original_filename,
        )

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        note.file_path,
        as_attachment=True,
        download_name=note.original_filename,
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


@app.route("/notes/<int:note_id>/ai-summary", methods=["POST"])
@login_required
def ai_summary(note_id):
    note = db.session.get(Note, note_id)
    user = get_current_user()
    if not note or (not note.is_verified and (not user or note.user_id != user.id)):
        return jsonify({"error": "Note not found."}), 404

    try:
        pdf_bytes = read_note_pdf_bytes(note)
        with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
            pdf_text = "\n".join(page.get_text("text") for page in document)
        if not pdf_text.strip():
            return jsonify({"error": "This PDF has no extractable text to summarize."}), 422
    except requests.RequestException as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        reason = f"HTTP {status_code}" if status_code else type(exc).__name__
        app.logger.error("Could not fetch note %s for AI extraction (%s).", note.id, reason)
        return jsonify({"error": "Could not fetch the PDF from storage."}), 502
    except (OSError, ValueError, RuntimeError) as exc:
        app.logger.error("Could not read note %s for AI extraction (%s).", note.id, type(exc).__name__)
        return jsonify({"error": "Could not read the PDF for text extraction."}), 502
    except Exception:
        app.logger.exception("PDF text extraction failed for note %s", note.id)
        return jsonify({"error": "Could not extract readable text from this PDF."}), 422

    try:
        return jsonify(generate_study_guide(pdf_text))
    except StudyGuideUnavailable as exc:
        return jsonify({"error": str(exc)}), 503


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
    branches = Branch.query.filter_by(is_active=True).all()
    user = get_current_user()
    default_branch = ("CV" if user and user.branch_code == "CE" else user.branch_code) if user else "CSE"
    selected_branch = normalize_branch(request.args.get("branch")) or default_branch or "CSE"
    selected_semester_number = parse_semester_number(
        request.args.get("semester", user.semester if user else 1)
    ) or 1
    selected_semester = f"Sem {selected_semester_number}"

    subjects = Subject.query.filter_by(
        branch_code=curriculum_branch_code(selected_branch),
        semester=selected_semester_number,
    ).order_by(Subject.code).all()

    progress_by_subject = {}
    subject_code_display = {
        subject.id: base_subject_code(subject.code, subject.branch_code)
        for subject in subjects
    }
    completed_modules = set()
    if user:
        progress_rows = SyllabusProgress.query.filter_by(user_id=user.id).all()
        completed_modules = {
            (row.subject_code, row.module_number)
            for row in progress_rows
            if row.completed
        }
        for subject in subjects:
            subject_progress = [
                (subject.code, f"Module {module.module_number}") in completed_modules
                for module in subject.modules
            ]
            progress_by_subject[subject.id] = {
                "completed": sum(subject_progress),
                "total": len(subject_progress),
                "percent": round(sum(subject_progress) * 100 / len(subject_progress))
                if subject_progress else 0,
            }

    return render_template(
        "syllabus.html",
        branches=branches,
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        semester_options=SEMESTER_OPTIONS,
        branch_options=BRANCH_OPTIONS,
        subjects=subjects,
        subject_code_display=subject_code_display,
        completed_modules=completed_modules,
        progress_by_subject=progress_by_subject,
    )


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

    if request.method == "POST":
        subject_code = request.form.get("subject_code", "").strip().upper()
        module_number = request.form.get("module_number", "").strip()
        branch = normalize_branch(request.form.get("branch"))
        semester = semester_label(request.form.get("semester"))
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        if (
            not subject_code
            or len(subject_code) > 30
            or module_number not in [f"Module {number}" for number in range(1, 6)] + ["Full Syllabus"]
            or not branch
            or not semester
            or not title
            or len(title) > 200
        ):
            flash("Complete the request form with valid subject and module details.", "error")
            return redirect(url_for("note_requests"))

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
    )


@app.route("/profile")
@login_required
def profile():
    """User profile and contribution history."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    my_notes = Note.query.filter_by(user_id=user.id).order_by(Note.created_at.desc()).all()
    return render_template("profile.html", user=user, notes=my_notes)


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
    app.run(host="127.0.0.1", port=5000, debug=True)
