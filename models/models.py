from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

db = SQLAlchemy()

def utc_now():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default="student", nullable=False)  # student, teacher, admin
    branch_code = db.Column(db.String(10), db.ForeignKey("branches.code"), nullable=True)
    semester = db.Column(db.Integer, default=1, nullable=False)
    dob = db.Column(db.Date, nullable=True)  # Kept private; not exposed to viewers
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    notes = db.relationship("Note", backref="uploader", lazy="dynamic", cascade="all, delete-orphan")
    ratings = db.relationship("Rating", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    branch = db.relationship("Branch", backref="enrolled_users")

    def to_dict(self, include_private=False):
        data = {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "branch_code": self.branch_code,
            "semester": self.semester,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_private:
            data["dob"] = self.dob.isoformat() if self.dob else None
        return data


class Branch(db.Model):
    __tablename__ = "branches"

    code = db.Column(db.String(10), primary_key=True)  # CSE, AIML, ISE, ECE, EEE, ME, CE
    name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    subjects = db.relationship("Subject", backref="branch", lazy="dynamic")

    def to_dict(self):
        return {
            "code": self.code,
            "name": self.name,
            "is_active": self.is_active,
        }


class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    branch_code = db.Column(db.String(10), db.ForeignKey("branches.code"), nullable=False)
    semester = db.Column(db.Integer, nullable=False)  # 1 or 2
    cycle = db.Column(db.String(20), default="Common", nullable=False)  # Physics, Chemistry, Common
    credits = db.Column(db.Integer, default=3, nullable=False)

    modules = db.relationship(
        "Module",
        backref="subject",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="Module.module_number",
    )
    syllabus_detail = db.relationship(
        "SyllabusDetail",
        backref="subject",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "branch_code": self.branch_code,
            "semester": self.semester,
            "cycle": self.cycle,
            "credits": self.credits,
        }


class Module(db.Model):
    __tablename__ = "modules"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False, index=True)
    module_number = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)

    __table_args__ = (
        db.UniqueConstraint("subject_id", "module_number", name="uq_subject_module"),
    )

    notes = db.relationship(
        "Note",
        backref="module",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "subject_id": self.subject_id,
            "module_number": self.module_number,
            "title": self.title,
            "description": self.description,
        }


class Note(db.Model):
    __tablename__ = "notes"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    module_id = db.Column(db.Integer, db.ForeignKey("modules.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    uploader_role = db.Column(db.String(20), default="student", nullable=False)  # student or teacher
    resource_type = db.Column(db.String(30), default="notes", nullable=False)  # notes, pyq, important_questions
    file_path = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    file_hash = db.Column(db.String(64), nullable=False, index=True)
    page_count = db.Column(db.Integer, default=0, nullable=False)
    is_verified = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    ratings = db.relationship(
        "Rating",
        backref="note",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    @property
    def average_rating(self):
        avg = db.session.query(func.avg(Rating.score)).filter(Rating.note_id == self.id).scalar()
        return round(float(avg), 1) if avg is not None else 0.0

    @property
    def rating_count(self):
        return db.session.query(func.count(Rating.id)).filter(Rating.note_id == self.id).scalar() or 0

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "module_id": self.module_id,
            "user_id": self.user_id,
            "uploader_name": self.uploader.full_name if self.uploader else "Anonymous",
            "uploader_role": self.uploader_role,
            "uploader_branch": self.uploader.branch_code if self.uploader else "",
            "uploader_semester": self.uploader.semester if self.uploader else 1,
            "resource_type": self.resource_type,
            "original_filename": self.original_filename,
            "file_size": self.file_size,
            "page_count": self.page_count,
            "average_rating": self.average_rating,
            "rating_count": self.rating_count,
            "created_at": self.created_at.strftime("%b %d, %Y") if self.created_at else "",
        }


class Rating(db.Model):
    __tablename__ = "ratings"

    id = db.Column(db.Integer, primary_key=True)
    note_id = db.Column(db.Integer, db.ForeignKey("notes.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)  # 1 to 5
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("note_id", "user_id", name="uq_note_user_rating"),
    )


class SyllabusDetail(db.Model):
    __tablename__ = "syllabus_details"

    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), unique=True, nullable=False)
    cie_pattern = db.Column(db.Text, nullable=True)
    see_pattern = db.Column(db.Text, nullable=True)
    textbooks = db.Column(db.Text, nullable=True)
    reference_books = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "subject_id": self.subject_id,
            "cie_pattern": self.cie_pattern,
            "see_pattern": self.see_pattern,
            "textbooks": self.textbooks,
            "reference_books": self.reference_books,
        }
