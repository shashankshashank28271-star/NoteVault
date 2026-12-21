# Database models that store NoteVault users, notes, and community data.
# Changes here can affect saved accounts, study materials, ratings, and posts.

from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

# CONTROLS: Stores the SQLAlchemy database instance for this module.
db = SQLAlchemy()


# CONTROLS: Returns the current UTC time for database timestamps.
def utc_now():
    return datetime.now(timezone.utc)


# CONTROLS: Defines the User class used by NoteVault.
class User(db.Model):
    # CONTROLS: Stores the tablename value for the User database model or settings class.
    __tablename__ = "users"

    # CONTROLS: Stores the id value for the User database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student display name for the User database model or settings class.
    full_name = db.Column(db.String(100), nullable=False)
    # CONTROLS: Stores the account email address for the User database model or settings class.
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    # CONTROLS: Stores the password hash value for the User database model or settings class.
    password_hash = db.Column(db.String(256), nullable=False)
    # CONTROLS: Stores the Supabase account identifier for the User database model or settings class.
    auth_user_id = db.Column(db.String(36), unique=True, nullable=True, index=True)
    # CONTROLS: Stores the role value for the User database model or settings class.
    role = db.Column(db.String(20), default="student", nullable=False)  # student, teacher, admin
    designation = db.Column(db.String(100), nullable=True)
    gender = db.Column(db.String(10), default="boy", nullable=False)
    # CONTROLS: Stores the selected academic branch code for the User database model or settings class.
    branch_code = db.Column(db.String(10), db.ForeignKey("branches.code"), nullable=True)
    # CONTROLS: Stores the semester value for the User database model or settings class.
    semester = db.Column(db.Integer, default=1, nullable=False)
    # CONTROLS: Stores the academic year value for the User database model or settings class.
    academic_year = db.Column(db.String(20), nullable=True)
    # CONTROLS: Stores the dob value for the User database model or settings class.
    dob = db.Column(db.Date, nullable=True)  # Kept private; not exposed to viewers
    # CONTROLS: Stores the created at value for the User database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # CONTROLS: Stores the notes value for the User database model or settings class.
    notes = db.relationship("Note", backref="uploader", lazy="dynamic", cascade="all, delete-orphan")
    # CONTROLS: Stores the ratings value for the User database model or settings class.
    ratings = db.relationship("Rating", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    # CONTROLS: Stores the upvotes value for the User database model or settings class.
    upvotes = db.relationship("Upvote", backref="user", cascade="all, delete-orphan")
    # CONTROLS: Stores the personal notes value for the User database model or settings class.
    personal_notes = db.relationship("PersonalNote", backref="user", cascade="all, delete-orphan")
    # CONTROLS: Stores the syllabus progress value for the User database model or settings class.
    syllabus_progress = db.relationship("SyllabusProgress", backref="user", cascade="all, delete-orphan")
    # CONTROLS: Stores the note requests value for the User database model or settings class.
    note_requests = db.relationship("NoteRequest", backref="requester", cascade="all, delete-orphan")
    # CONTROLS: Stores the branch value for the User database model or settings class.
    branch = db.relationship("Branch", backref="enrolled_users")

    # CONTROLS: Converts this database record to a dictionary for API responses.
    def to_dict(self, include_private=False):
        # CONTROLS: Stores the data value for the to dict workflow.
        data = {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "branch_code": self.branch_code,
            "semester": self.semester,
            "academic_year": self.academic_year,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_private:
            # CONTROLS: Stores the dob value for the to dict workflow.
            data["dob"] = self.dob.isoformat() if self.dob else None
        return data


# CONTROLS: Defines the Branch class used by NoteVault.
class Branch(db.Model):
    # CONTROLS: Stores the tablename value for the Branch database model or settings class.
    __tablename__ = "branches"


    # CONTROLS: Stores the code value for the Branch database model or settings class.
    code = db.Column(db.String(10), primary_key=True)  # CSE, AIML, ISE, ECE, EEE, ME, CE
    # CONTROLS: Stores the name value for the Branch database model or settings class.
    name = db.Column(db.String(100), nullable=False)
    # CONTROLS: Stores the is active value for the Branch database model or settings class.
    is_active = db.Column(db.Boolean, default=True, nullable=False)


    # CONTROLS: Stores the subjects value for the Branch database model or settings class.
    subjects = db.relationship("Subject", backref="branch", lazy="dynamic")

    # CONTROLS: Converts this database record to a dictionary for API responses.
    def to_dict(self):
        return {
            "code": self.code,
            "name": self.name,
            "is_active": self.is_active,
        }



# CONTROLS: Defines the Subject class used by NoteVault.
class Subject(db.Model):
    # CONTROLS: Stores the tablename value for the Subject database model or settings class.
    __tablename__ = "subjects"

    # CONTROLS: Stores the id value for the Subject database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the code value for the Subject database model or settings class.
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    # CONTROLS: Stores the name value for the Subject database model or settings class.
    name = db.Column(db.String(150), nullable=False)
    # CONTROLS: Stores the selected academic branch code for the Subject database model or settings class.
    branch_code = db.Column(db.String(10), db.ForeignKey("branches.code"), nullable=False)
    # CONTROLS: Stores the semester value for the Subject database model or settings class.
    semester = db.Column(db.Integer, nullable=False)  # 1 or 2
    # CONTROLS: Stores the cycle value for the Subject database model or settings class.
    cycle = db.Column(db.String(20), default="Common", nullable=False)  # Physics, Chemistry, Common
    # CONTROLS: Stores the credits value for the Subject database model or settings class.
    credits = db.Column(db.Integer, default=3, nullable=False)

    # CONTROLS: Stores the modules value for the Subject database model or settings class.
    modules = db.relationship(
        "Module",
        backref="subject",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="Module.module_number",
    )
    # CONTROLS: Stores the syllabus detail value for the Subject database model or settings class.
    syllabus_detail = db.relationship(
        "SyllabusDetail",
        backref="subject",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # CONTROLS: Converts this database record to a dictionary for API responses.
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



# CONTROLS: Defines the Module class used by NoteVault.
class Module(db.Model):
    # CONTROLS: Stores the tablename value for the Module database model or settings class.
    __tablename__ = "modules"

    # CONTROLS: Stores the id value for the Module database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the subject id value for the Module database model or settings class.
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False, index=True)
    # CONTROLS: Stores the module number value for the Module database model or settings class.
    module_number = db.Column(db.Integer, nullable=False)
    # CONTROLS: Stores the title value for the Module database model or settings class.
    title = db.Column(db.String(200), nullable=False)
    # CONTROLS: Stores the description value for the Module database model or settings class.
    description = db.Column(db.Text, nullable=True)

    # CONTROLS: Stores the table args value for the Module database model or settings class.
    __table_args__ = (
        db.UniqueConstraint("subject_id", "module_number", name="uq_subject_module"),
    )


    # CONTROLS: Stores the notes value for the Module database model or settings class.
    notes = db.relationship(
        "Note",
        backref="module",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )


    # CONTROLS: Converts this database record to a dictionary for API responses.
    def to_dict(self):
        return {
            "id": self.id,
            "subject_id": self.subject_id,
            "module_number": self.module_number,
            "title": self.title,
            "description": self.description,
        }



# CONTROLS: Defines the Note class used by NoteVault.
class Note(db.Model):
    # CONTROLS: Stores the tablename value for the Note database model or settings class.
    __tablename__ = "notes"

    # CONTROLS: Stores the id value for the Note database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the title value for the Note database model or settings class.
    title = db.Column(db.String(200), nullable=False)
    # CONTROLS: Stores the description value for the Note database model or settings class.
    description = db.Column(db.Text, nullable=True)
    # CONTROLS: Stores the module id value for the Note database model or settings class.
    module_id = db.Column(db.Integer, db.ForeignKey("modules.id"), nullable=True, index=True)
    # CONTROLS: Stores the student account identifier for the Note database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the uploader role value for the Note database model or settings class.
    uploader_role = db.Column(db.String(20), default="student", nullable=False)  # student or teacher
    # CONTROLS: Stores the semester value for the Note database model or settings class.
    semester = db.Column(db.String(10), default="Sem 1", nullable=False)
    # CONTROLS: Stores the branch value for the Note database model or settings class.
    branch = db.Column(db.String(10), default="CSE", nullable=False)
    # CONTROLS: Stores the subject code value for the Note database model or settings class.
    subject_code = db.Column(db.String(20), default="", nullable=False, index=True)
    # CONTROLS: Stores the module number value for the Note database model or settings class.
    module_number = db.Column(db.String(30), default="Full Syllabus", nullable=False)
    # CONTROLS: Stores the resource type value for the Note database model or settings class.
    resource_type = db.Column(db.String(30), default="Study Notes", nullable=False)
    # CONTROLS: Stores the exam year value for the Note database model or settings class.
    exam_year = db.Column(db.String(4), nullable=True)
    # CONTROLS: Stores the file path value for the Note database model or settings class.
    file_path = db.Column(db.String(255), nullable=False)
    # CONTROLS: Stores the file url value for the Note database model or settings class.
    file_url = db.Column(db.String(2048), nullable=True)
    # CONTROLS: Stores the original filename value for the Note database model or settings class.
    original_filename = db.Column(db.String(255), nullable=False)
    # CONTROLS: Stores the content type value for the Note database model or settings class.
    content_type = db.Column(db.String(100), default="application/pdf", nullable=False)
    # CONTROLS: Stores the document size in bytes for the Note database model or settings class.
    file_size = db.Column(db.Integer, nullable=False)
    # CONTROLS: Stores the file hash value for the Note database model or settings class.
    file_hash = db.Column(db.String(64), nullable=False, index=True)
    # CONTROLS: Stores the page count value for the Note database model or settings class.
    page_count = db.Column(db.Integer, default=0, nullable=False)
    # CONTROLS: Stores the upvotes value for the Note database model or settings class.
    upvotes = db.Column(db.Integer, default=0, nullable=False)
    # CONTROLS: Stores the downloads value for the Note database model or settings class.
    downloads = db.Column(db.Integer, default=0, nullable=False)
    views = db.Column(db.Integer, default=0, nullable=False)
    student_downloads = db.Column(db.Integer, default=0, nullable=False)
    # CONTROLS: Stores the is verified value for the Note database model or settings class.
    is_verified = db.Column(db.Boolean, default=True, nullable=False)
    is_teacher_verified = db.Column(db.Boolean, default=False, nullable=False)
    is_pinned = db.Column(db.Boolean, default=False, nullable=False)
    # CONTROLS: Stores the created at value for the Note database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # CONTROLS: Stores the ratings value for the Note database model or settings class.
    ratings = db.relationship(
        "Rating",
        backref="note",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    # CONTROLS: Stores the upvote records value for the Note database model or settings class.
    upvote_records = db.relationship("Upvote", backref="note", cascade="all, delete-orphan")
    # CONTROLS: Stores the personal notes value for the Note database model or settings class.
    personal_notes = db.relationship("PersonalNote", backref="note", cascade="all, delete-orphan")
    # CONTROLS: Stores the requests fulfilled value for the Note database model or settings class.
    requests_fulfilled = db.relationship("NoteRequest", backref="fulfilled_note", foreign_keys="NoteRequest.fulfilled_note_id")

    @property
    # CONTROLS: Handles average rating for the current NoteVault workflow.
    def average_rating(self):
        # CONTROLS: Stores the avg value for the average rating workflow.
        avg = db.session.query(func.avg(Rating.score)).filter(Rating.note_id == self.id).scalar()
        return round(float(avg), 1) if avg is not None else 0.0


    @property
    # CONTROLS: Handles rating count for the current NoteVault workflow.
    def rating_count(self):
        return db.session.query(func.count(Rating.id)).filter(Rating.note_id == self.id).scalar() or 0


    # CONTROLS: Converts this database record to a dictionary for API responses.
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
            "semester": self.semester,
            "branch": self.branch,
            "subject_code": self.subject_code,
            "module_number": self.module_number,
            "exam_year": self.exam_year,
            "original_filename": self.original_filename,
            "file_size": self.file_size,
            "page_count": self.page_count,
            "upvotes": self.upvotes,
            "downloads": self.downloads,
            "views": self.views,
            "student_downloads": self.student_downloads,
            "average_rating": self.average_rating,
            "rating_count": self.rating_count,
            "created_at": self.created_at.strftime("%b %d, %Y") if self.created_at else "",
        }


class Announcement(db.Model):
    __tablename__ = "announcements"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    branch = db.Column(db.String(10), nullable=False, index=True)
    semester = db.Column(db.String(10), nullable=False, index=True)
    target_branch = db.Column(db.String(10), nullable=False, default="all")
    target_semester = db.Column(db.Integer, nullable=True)
    target_section = db.Column(db.String(20), nullable=False, default="all")
    message = db.Column(db.String(280), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)



# CONTROLS: Defines the Rating class used by NoteVault.
class Rating(db.Model):
    # CONTROLS: Stores the tablename value for the Rating database model or settings class.
    __tablename__ = "ratings"


    # CONTROLS: Stores the id value for the Rating database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the note id value for the Rating database model or settings class.
    note_id = db.Column(db.Integer, db.ForeignKey("notes.id"), nullable=False, index=True)
    # CONTROLS: Stores the student account identifier for the Rating database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the score value for the Rating database model or settings class.
    score = db.Column(db.Integer, nullable=False)  # 1 to 5
    # CONTROLS: Stores the created at value for the Rating database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # CONTROLS: Stores the table args value for the Rating database model or settings class.
    __table_args__ = (
        db.UniqueConstraint("note_id", "user_id", name="uq_note_user_rating"),
    )


# CONTROLS: Defines the Upvote class used by NoteVault.
class Upvote(db.Model):
    # CONTROLS: Stores the tablename value for the Upvote database model or settings class.
    __tablename__ = "upvotes"

    # CONTROLS: Stores the id value for the Upvote database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student account identifier for the Upvote database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the note id value for the Upvote database model or settings class.
    note_id = db.Column(db.Integer, db.ForeignKey("notes.id"), nullable=False, index=True)


    # CONTROLS: Stores the table args value for the Upvote database model or settings class.
    __table_args__ = (
        db.UniqueConstraint("user_id", "note_id", name="uq_user_note_upvote"),
    )



# CONTROLS: Defines the PersonalNote class used by NoteVault.
class PersonalNote(db.Model):
    # CONTROLS: Stores the tablename value for the PersonalNote database model or settings class.
    __tablename__ = "personal_notes"

    # CONTROLS: Stores the id value for the PersonalNote database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student account identifier for the PersonalNote database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the note id value for the PersonalNote database model or settings class.
    note_id = db.Column(db.Integer, db.ForeignKey("notes.id"), nullable=False, index=True)
    # CONTROLS: Stores the content value for the PersonalNote database model or settings class.
    content = db.Column(db.Text, default="", nullable=False)
    # CONTROLS: Stores the updated at value for the PersonalNote database model or settings class.
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    # CONTROLS: Stores the table args value for the PersonalNote database model or settings class.
    __table_args__ = (
        db.UniqueConstraint("user_id", "note_id", name="uq_user_note_scratchpad"),
    )



# CONTROLS: Defines the SyllabusProgress class used by NoteVault.
class SyllabusProgress(db.Model):
    # CONTROLS: Stores the tablename value for the SyllabusProgress database model or settings class.
    __tablename__ = "syllabus_progress"

    # CONTROLS: Stores the id value for the SyllabusProgress database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student account identifier for the SyllabusProgress database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the subject code value for the SyllabusProgress database model or settings class.
    subject_code = db.Column(db.String(30), nullable=False, index=True)
    # CONTROLS: Stores the module number value for the SyllabusProgress database model or settings class.
    module_number = db.Column(db.String(30), nullable=False)
    # CONTROLS: Stores the completed value for the SyllabusProgress database model or settings class.
    completed = db.Column(db.Boolean, default=False, nullable=False)

    # CONTROLS: Stores the table args value for the SyllabusProgress database model or settings class.
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "subject_code",
            "module_number",
            name="uq_user_subject_module_progress",
        ),
    )



# CONTROLS: Defines the NoteRequest class used by NoteVault.
class NoteRequest(db.Model):
    # CONTROLS: Stores the tablename value for the NoteRequest database model or settings class.
    __tablename__ = "note_requests"

    # CONTROLS: Stores the id value for the NoteRequest database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student account identifier for the NoteRequest database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the subject code value for the NoteRequest database model or settings class.
    subject_code = db.Column(db.String(30), nullable=False, index=True)
    # CONTROLS: Stores the module number value for the NoteRequest database model or settings class.
    module_number = db.Column(db.String(30), nullable=False)
    # CONTROLS: Stores the branch value for the NoteRequest database model or settings class.
    branch = db.Column(db.String(10), default="CSE", nullable=False)
    # CONTROLS: Stores the semester value for the NoteRequest database model or settings class.
    semester = db.Column(db.String(10), default="Sem 1", nullable=False)
    # CONTROLS: Stores the title value for the NoteRequest database model or settings class.
    title = db.Column(db.String(200), nullable=False)
    # CONTROLS: Stores the description value for the NoteRequest database model or settings class.
    description = db.Column(db.Text, nullable=True)
    # CONTROLS: Stores the status value for the NoteRequest database model or settings class.
    status = db.Column(db.String(20), default="open", nullable=False, index=True)
    # CONTROLS: Stores the fulfilled note id value for the NoteRequest database model or settings class.
    fulfilled_note_id = db.Column(db.Integer, db.ForeignKey("notes.id"), nullable=True)
    # CONTROLS: Stores the created at value for the NoteRequest database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # CONTROLS: Stores the table args value for the NoteRequest database model or settings class.
    __table_args__ = (
        db.CheckConstraint("status IN ('open', 'fulfilled')", name="ck_note_request_status"),
    )


# CONTROLS: Defines the SyllabusDetail class used by NoteVault.
class SyllabusDetail(db.Model):
    # CONTROLS: Stores the tablename value for the SyllabusDetail database model or settings class.
    __tablename__ = "syllabus_details"

    # CONTROLS: Stores the id value for the SyllabusDetail database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the subject id value for the SyllabusDetail database model or settings class.
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), unique=True, nullable=False)
    # CONTROLS: Stores the cie pattern value for the SyllabusDetail database model or settings class.
    cie_pattern = db.Column(db.Text, nullable=True)
    # CONTROLS: Stores the see pattern value for the SyllabusDetail database model or settings class.
    see_pattern = db.Column(db.Text, nullable=True)
    # CONTROLS: Stores the textbooks value for the SyllabusDetail database model or settings class.
    textbooks = db.Column(db.Text, nullable=True)
    # CONTROLS: Stores the reference books value for the SyllabusDetail database model or settings class.
    reference_books = db.Column(db.Text, nullable=True)

    # CONTROLS: Converts this database record to a dictionary for API responses.
    def to_dict(self):
        return {
            "id": self.id,
            "subject_id": self.subject_id,
            "cie_pattern": self.cie_pattern,
            "see_pattern": self.see_pattern,
            "textbooks": self.textbooks,
            "reference_books": self.reference_books,
        }



# CONTROLS: Defines the CommunityPost class used by NoteVault.
class CommunityPost(db.Model):
    # CONTROLS: Stores the tablename value for the CommunityPost database model or settings class.
    __tablename__ = "community_posts"

    # CONTROLS: Stores the id value for the CommunityPost database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the student account identifier for the CommunityPost database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the selected academic branch code for the CommunityPost database model or settings class.
    branch_code = db.Column(db.String(10), nullable=False, index=True)
    # CONTROLS: Stores the content value for the CommunityPost database model or settings class.
    content = db.Column(db.String(500), nullable=False)
    # CONTROLS: Stores the image path value for the CommunityPost database model or settings class.
    image_path = db.Column(db.String(255), nullable=True)
    # CONTROLS: Stores the created at value for the CommunityPost database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    # CONTROLS: Stores the author value for the CommunityPost database model or settings class.
    author = db.relationship("User")
    # CONTROLS: Stores the replies value for the CommunityPost database model or settings class.
    replies = db.relationship(
        "CommunityReply",
        backref="post",
        lazy="select",
        cascade="all, delete-orphan",
        order_by="CommunityReply.created_at",
    )
    # CONTROLS: Stores the likes value for the CommunityPost database model or settings class.
    likes = db.relationship(
        "CommunityLike",
        backref="post",
        lazy="select",
        cascade="all, delete-orphan",
    )


# CONTROLS: Defines the CommunityReply class used by NoteVault.
class CommunityReply(db.Model):
    # CONTROLS: Stores the tablename value for the CommunityReply database model or settings class.
    __tablename__ = "community_replies"

    # CONTROLS: Stores the id value for the CommunityReply database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the post id value for the CommunityReply database model or settings class.
    post_id = db.Column(
        db.Integer, db.ForeignKey("community_posts.id"), nullable=False, index=True
    )
    # CONTROLS: Stores the student account identifier for the CommunityReply database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the content value for the CommunityReply database model or settings class.
    content = db.Column(db.String(500), nullable=False)
    # CONTROLS: Stores the created at value for the CommunityReply database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    # CONTROLS: Stores the author value for the CommunityReply database model or settings class.
    author = db.relationship("User")


# CONTROLS: Defines the CommunityLike class used by NoteVault.
class CommunityLike(db.Model):
    # CONTROLS: Stores the tablename value for the CommunityLike database model or settings class.
    __tablename__ = "community_likes"

    # CONTROLS: Stores the id value for the CommunityLike database model or settings class.
    id = db.Column(db.Integer, primary_key=True)
    # CONTROLS: Stores the post id value for the CommunityLike database model or settings class.
    post_id = db.Column(
        db.Integer, db.ForeignKey("community_posts.id"), nullable=False, index=True
    )
    # CONTROLS: Stores the student account identifier for the CommunityLike database model or settings class.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    # CONTROLS: Stores the created at value for the CommunityLike database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    # CONTROLS: Stores the table args value for the CommunityLike database model or settings class.
    __table_args__ = (
        db.UniqueConstraint("post_id", "user_id", name="uq_community_post_user_like"),
    )


# CONTROLS: Defines the SupabaseAuthSession class used by NoteVault.
class SupabaseAuthSession(db.Model):
    # CONTROLS: Stores the tablename value for the SupabaseAuthSession database model or settings class.
    __tablename__ = "supabase_auth_sessions"

    # CONTROLS: Stores the session id value for the SupabaseAuthSession database model or settings class.
    session_id = db.Column(db.String(64), primary_key=True)
    # CONTROLS: Stores the supabase user id value for the SupabaseAuthSession database model or settings class.
    supabase_user_id = db.Column(db.String(36), nullable=False, index=True)
    # CONTROLS: Stores the access token encrypted value for the SupabaseAuthSession database model or settings class.
    access_token_encrypted = db.Column(db.Text, nullable=False)
    # CONTROLS: Stores the refresh token encrypted value for the SupabaseAuthSession database model or settings class.
    refresh_token_encrypted = db.Column(db.Text, nullable=False)
    # CONTROLS: Stores the expires at value for the SupabaseAuthSession database model or settings class.
    expires_at = db.Column(db.Integer, nullable=True)
    # CONTROLS: Stores the created at value for the SupabaseAuthSession database model or settings class.
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
