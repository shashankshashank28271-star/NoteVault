import os
import re
import uuid
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
    send_from_directory,
    abort,
)
from flask_session import Session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from config import Config
from models.models import (
    db,
    User,
    Branch,
    Subject,
    Module,
    Note,
    Rating,
    SyllabusDetail,
)
from services.pdf_validator import validate_pdf_file
from services.seed_curriculum import seed_curriculum_data
from services.ai_service import (
    extract_text_from_pdf,
    summarize_note_with_groq,
    generate_flashcards_with_groq,
    verify_note_with_groq,
    get_groq_client,
)

# ==================================================
# 1. APPLICATION SETUP & CONFIGURATION
# ==================================================

app = Flask(__name__)
app.config.from_object(Config)

# Initialize extensions
db.init_app(app)
Session(app)

# Ensure required runtime folders exist
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(app.config["SESSION_FILE_DIR"], exist_ok=True)


# ==================================================
# 2. DATABASE INITIALIZATION & AUTO-SEED
# ==================================================

with app.app_context():
    db.create_all()
    # Check if database needs seeding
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
# 3. AUTHENTICATION & ACCESS CONTROL HELPERS
# ==================================================

def get_current_user():
    """Retrieve the currently logged-in user instance, if any."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def login_required(f):
    """Enforce authentication on protected routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*allowed_roles):
    """Enforce specific role-based permissions."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login to continue.", "error")
                return redirect(url_for("login"))
            user = get_current_user()
            if not user or user.role not in allowed_roles:
                flash("Access denied. You do not have permission to view this resource.", "error")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


@app.context_processor
def inject_user_context():
    """Make current_user and active session variables available across all templates."""
    user = get_current_user()
    return {
        "current_user": user,
        "is_authenticated": user is not None,
    }


# ==================================================
# 4. PUBLIC & AUTHENTICATION ROUTES
# ==================================================

@app.route("/")
def home():
    """Landing page."""
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Student and Contributor Registration."""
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

        # Input validation
        if not all([full_name, email, branch_code, semester_str, password, confirm_password]):
            flash("Please complete all required fields.", "error")
            return render_template("register.html", branches=branches)

        if len(full_name) > 100 or len(email) > 120:
            flash("Name or email is too long.", "error")
            return render_template("register.html", branches=branches)

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid email address.", "error")
            return render_template("register.html", branches=branches)

        branch = db.session.get(Branch, branch_code)
        if not branch:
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

        # Check existing user
        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please login.", "error")
            return redirect(url_for("login"))

        # Create user with secure password hash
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

            # Set session
            session.clear()
            session["user_id"] = new_user.id
            session["user_name"] = new_user.full_name
            session["user_role"] = new_user.role
            session["branch_code"] = new_user.branch_code
            session["semester"] = new_user.semester
            session.permanent = True

            flash("Registration successful! Welcome to NoteVault.", "success")
            return redirect(url_for("dashboard"))

        except Exception as exc:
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
        if next_page and next_page.startswith("/"):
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
# 5. STUDENT & TEACHER DASHBOARD
# ==================================================

@app.route("/dashboard")
@login_required
def dashboard():
    """Modern User Dashboard."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    # Fetch user statistics and recent resources
    recent_notes = (
        Note.query.filter_by(is_verified=True)
        .order_by(Note.created_at.desc())
        .limit(6)
        .all()
    )

    my_uploads_count = Note.query.filter_by(user_id=user.id).count()

    return render_template(
        "dashboard.html",
        user=user,
        recent_notes=recent_notes,
        my_uploads_count=my_uploads_count,
    )


# ==================================================
# 6. FEATURE 3: SELECTION-BASED FIND NOTES
# ==================================================

@app.route("/find-notes")
@login_required
def find_notes():
    """
    Selection-Based Notes Discovery:
    Branch -> Semester -> Subject -> Module -> Notes Cards.
    """
    branches = Branch.query.filter_by(is_active=True).all()
    user = get_current_user()

    # Pre-select user's branch and semester if available
    default_branch = request.args.get("branch", user.branch_code if user else "CSE")
    default_semester = int(request.args.get("semester", user.semester if user else 1))

    return render_template(
        "find_notes.html",
        branches=branches,
        default_branch=default_branch,
        default_semester=default_semester,
    )


# ==================================================
# 7. FEATURE 4: UPLOAD NOTES & MULTI-LAYER PDF PIPELINE
# ==================================================

@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload_note():
    """
    Upload Academic PDF Notes with multi-layer verification:
    - Magic byte (%PDF-)
    - Extension check
    - SHA-256 duplicate detection
    - PyMuPDF structural parsing
    """
    user = get_current_user()
    branches = Branch.query.filter_by(is_active=True).all()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        branch_code = request.form.get("branch", "").strip().upper()
        semester_str = request.form.get("semester", "").strip()
        subject_id_str = request.form.get("subject_id", "").strip()
        module_id_str = request.form.get("module_id", "").strip()
        resource_type = request.form.get("resource_type", "notes").strip().lower()

        # Required fields check
        if not all([title, branch_code, semester_str, subject_id_str, module_id_str]):
            flash("Please fill in all required academic selection fields.", "error")
            return render_template("upload.html", branches=branches, user=user)

        if "file" not in request.files:
            flash("Please select a PDF file to upload.", "error")
            return render_template("upload.html", branches=branches, user=user)

        pdf_file = request.files["file"]

        # Validate module belongs to subject
        try:
            subject_id = int(subject_id_str)
            module_id = int(module_id_str)
        except ValueError:
            flash("Invalid subject or module selection.", "error")
            return render_template("upload.html", branches=branches, user=user)

        module = Module.query.filter_by(id=module_id, subject_id=subject_id).first()
        if not module:
            flash("The selected module does not match the chosen subject.", "error")
            return render_template("upload.html", branches=branches, user=user)

        # Multi-layer PDF Validation
        is_valid, error_msg, metadata = validate_pdf_file(pdf_file, check_duplicate=True)
        if not is_valid:
            flash(error_msg, "error")
            return render_template("upload.html", branches=branches, user=user)

        # Generate unique storage filename
        unique_filename = f"{uuid.uuid4().hex}.pdf"
        file_save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)

        try:
            # Save file to secure uploads directory
            pdf_file.seek(0)
            pdf_file.save(file_save_path)

            # Store metadata in SQLite
            new_note = Note(
                title=title,
                description=description,
                module_id=module.id,
                user_id=user.id,
                uploader_role=user.role,
                resource_type=resource_type if resource_type in ["notes", "pyq", "important_questions"] else "notes",
                file_path=unique_filename,
                original_filename=secure_filename(metadata["original_filename"]),
                file_size=metadata["file_size"],
                file_hash=metadata["file_hash"],
                page_count=metadata["page_count"],
                is_verified=True,
            )

            db.session.add(new_note)
            db.session.commit()

            flash("Note uploaded successfully and verified!", "success")
            return redirect(url_for("view_note", note_id=new_note.id))

        except Exception as exc:
            db.session.rollback()
            if os.path.exists(file_save_path):
                os.remove(file_save_path)
            app.logger.exception("Upload processing error")
            flash("An error occurred while saving the note. Please try again.", "error")

    return render_template("upload.html", branches=branches, user=user)


# ==================================================
# 8. FEATURE 6: NOTES VIEWER & SECURE DOWNLOAD
# ==================================================

@app.route("/notes/view/<int:note_id>")
@login_required
def view_note(note_id):
    """Note Detail and Viewer page."""
    note = db.session.get(Note, note_id)
    if not note:
        abort(404)
    user = get_current_user()

    # Check if the current user has already rated this note
    existing_rating = (
        Rating.query.filter_by(note_id=note.id, user_id=user.id).first()
        if user
        else None
    )

    return render_template(
        "note_detail.html",
        note=note,
        user_rating=existing_rating.score if existing_rating else 0,
    )


@app.route("/notes/preview/<int:note_id>")
@login_required
def preview_note_pdf(note_id):
    """Serve the raw PDF file for inline browser rendering in the viewer."""
    note = db.session.get(Note, note_id)
    if not note:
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
    """Download the PDF file safely with its original filename."""
    note = db.session.get(Note, note_id)
    if not note:
        abort(404)
    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        note.file_path,
        as_attachment=True,
        download_name=note.original_filename,
    )


# ==================================================
# 9. FEATURE 7: 5-STAR RATINGS SYSTEM
# ==================================================

@app.route("/notes/rate/<int:note_id>", methods=["POST"])
@login_required
def rate_note(note_id):
    """Submit or update a 1-5 star rating for a note."""
    note = db.session.get(Note, note_id)
    if not note:
        abort(404)
    user = get_current_user()

    score_str = request.form.get("score") or request.json.get("score") if request.is_json else None
    if not score_str:
        return jsonify({"success": False, "error": "Rating score is required."}), 400

    try:
        score = int(score_str)
        if not (1 <= score <= 5):
            return jsonify({"success": False, "error": "Score must be between 1 and 5."}), 400
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "Invalid score value."}), 400

    # Prevent rating own uploaded notes
    if note.user_id == user.id:
        return jsonify({"success": False, "error": "You cannot rate your own uploaded notes."}), 400

    # Upsert rating (one per user per note)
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
# 9.1 GROQ AI STUDY COMPANION & VERIFICATION
# ==================================================

@app.route("/api/notes/<int:note_id>/ai/summary", methods=["POST"])
@login_required
def api_note_summary(note_id):
    """Generate an AI summary using Groq."""
    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"success": False, "error": "Note not found."}), 404

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
    text = extract_text_from_pdf(full_path)
    result = summarize_note_with_groq(text, note.title)
    return jsonify(result)


@app.route("/api/notes/<int:note_id>/ai/flashcards", methods=["POST"])
@login_required
def api_note_flashcards(note_id):
    """Generate interactive revision flashcards using Groq."""
    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"success": False, "error": "Note not found."}), 404

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
    text = extract_text_from_pdf(full_path)
    result = generate_flashcards_with_groq(text, note.title)
    return jsonify(result)


@app.route("/api/notes/<int:note_id>/ai/verify", methods=["POST"])
@login_required
def api_note_verify(note_id):
    """Verify document relevance against official curriculum using Groq."""
    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"success": False, "error": "Note not found."}), 404

    full_path = os.path.join(app.config["UPLOAD_FOLDER"], note.file_path)
    text = extract_text_from_pdf(full_path, max_pages=3)
    result = verify_note_with_groq(
        text,
        note.title,
        note.module.subject.name,
        f"Module {note.module.module_number}: {note.module.title}",
    )
    return jsonify(result)


# ==================================================
# 10. FEATURE 8: VERIFIED RRCE SYLLABUS EXPLORER
# ==================================================

@app.route("/syllabus")
def syllabus():
    """
    Verified RRCE 2026-2027 First Year B.E. Syllabus Explorer:
    Branch Selection -> Semester Selection -> Subject Selection -> Detailed Syllabus.
    """
    branches = Branch.query.filter_by(is_active=True).all()
    user = get_current_user()

    selected_branch = request.args.get("branch", user.branch_code if user else "CSE")
    selected_semester = int(request.args.get("semester", user.semester if user else 1))
    selected_subject_id = request.args.get("subject_id", type=int)

    subjects = (
        Subject.query.filter_by(branch_code=selected_branch, semester=selected_semester)
        .order_by(Subject.code)
        .all()
    )

    selected_subject = None
    if selected_subject_id:
        selected_subject = db.session.get(Subject, selected_subject_id)
    if not selected_subject and subjects:
        selected_subject = subjects[0]

    return render_template(
        "syllabus.html",
        branches=branches,
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        subjects=subjects,
        selected_subject=selected_subject,
    )


# ==================================================
# 11. FEATURE 10: USER PROFILE
# ==================================================

@app.route("/profile")
@login_required
def profile():
    """User profile and contribution history."""
    user = get_current_user()
    my_notes = Note.query.filter_by(user_id=user.id).order_by(Note.created_at.desc()).all()

    return render_template(
        "profile.html",
        user=user,
        notes=my_notes,
    )


# ==================================================
# 12. REST API FOR CASCADE NAVIGATION (FIND NOTES & UPLOAD)
# ==================================================

@app.route("/api/curriculum/branches")
def api_branches():
    """Return all active branches."""
    branches = Branch.query.filter_by(is_active=True).all()
    return jsonify([b.to_dict() for b in branches])


@app.route("/api/curriculum/subjects")
def api_subjects():
    """Return subjects for a given branch and semester."""
    branch = request.args.get("branch", "").strip().upper()
    semester = request.args.get("semester", type=int)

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
    """Return verified notes filtered by module_id."""
    module_id = request.args.get("module_id", type=int)
    if not module_id:
        return jsonify({"error": "module_id is required"}), 400

    notes = (
        Note.query.filter_by(module_id=module_id, is_verified=True)
        .order_by(Note.created_at.desc())
        .all()
    )
    return jsonify([n.to_dict() for n in notes])


# ==================================================
# 13. APPLICATION RUNNER
# ==================================================

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
    )
