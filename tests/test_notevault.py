"""
Automated Comprehensive Test Suite for NoteVault
Validates:
1. Authentication (Register, Login, Session, Password Hashing)
2. Curriculum Navigation APIs (Branches, Subjects, Modules)
3. Multi-layer PDF Upload Validation (Non-PDF, Corrupt PDF, Valid PDF, Duplicate PDF)
4. Selection-Based Discovery (Find Notes)
5. Notes Detail, View & Secure Download
6. 5-Star Rating System & Constraints
7. Syllabus Explorer & Assessment Blueprint
8. User Profile & Contribution History
"""

import io
import json
import os
import hashlib
import unittest
from unittest.mock import Mock, patch
import pymupdf as fitz
import requests
from docx import Document
from werkzeug.datastructures import FileStorage
from app import app, db, validate_upload_file
from models import (
    User,
    Branch,
    Subject,
    Module,
    Note,
    Rating,
    SyllabusDetail,
    PersonalNote,
    SyllabusProgress,
    NoteRequest,
    Upvote,
)
from services.ai_service import (
    AIServiceUnavailable,
    generate_flashcards,
    generate_summary,
    get_groq_client,
)
from services import storage_service


class NoteVaultTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        prior_auth_test_setting = app.config.get("AUTH_TEST_LOCAL_LOGIN")
        app.config["AUTH_TEST_LOCAL_LOGIN"] = True
        if prior_auth_test_setting is None:
            self.addCleanup(app.config.pop, "AUTH_TEST_LOCAL_LOGIN", None)
        else:
            self.addCleanup(
                app.config.__setitem__,
                "AUTH_TEST_LOCAL_LOGIN",
                prior_auth_test_setting,
            )
        self.client = app.test_client()
        contributors_patch = patch("app.get_top_contributors", return_value=[])
        contributors_patch.start()
        self.addCleanup(contributors_patch.stop)

        with app.app_context():
            # Create a test student and test teacher if not existing
            self.student_email = "student_test@rrce.edu"
            self.teacher_email = "teacher_test@rrce.edu"

            student = User.query.filter_by(email=self.student_email).first()
            if not student:
                from werkzeug.security import generate_password_hash
                student = User(
                    full_name="Test Student",
                    email=self.student_email,
                    password_hash=generate_password_hash("StudentPass123!"),
                    role="student",
                    branch_code="CSE",
                    semester=1,
                )
                db.session.add(student)

            teacher = User.query.filter_by(email=self.teacher_email).first()
            if not teacher:
                from werkzeug.security import generate_password_hash
                teacher = User(
                    full_name="Test Teacher",
                    email=self.teacher_email,
                    password_hash=generate_password_hash("TeacherPass123!"),
                    role="teacher",
                    branch_code="CSE",
                    semester=1,
                )
                db.session.add(teacher)

            student.full_name = "Test Student"
            teacher.full_name = "Test Teacher"
            db.session.commit()
            self.student_id = student.id
            self.teacher_id = teacher.id

    def create_mock_pdf(self, title="Mock Note Content"):
        """Generate a valid in-memory PDF using PyMuPDF."""
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 72), f"NoteVault RRCE Academic Test: {title}")
        page.insert_text((50, 100), "Module 1 Calculus and Differential Equations.")
        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes

    def create_mock_docx(self, text="Document text for extraction."):
        document = Document()
        document.add_paragraph(text)
        output = io.BytesIO()
        document.save(output)
        return output.getvalue()

    def test_docx_upload_validation_extracts_text_and_sha256(self):
        contents = self.create_mock_docx("DOCX extraction stays local.")
        uploaded_file = FileStorage(
            stream=io.BytesIO(contents),
            filename="../study guide.docx",
        )

        valid, error, metadata = validate_upload_file(uploaded_file)

        self.assertTrue(valid, error)
        self.assertEqual(metadata["file_hash"], hashlib.sha256(contents).hexdigest())
        self.assertEqual(metadata["original_filename"], "study_guide.docx")
        self.assertIn("DOCX extraction stays local.", metadata["extracted_text"])
        self.assertEqual(metadata["page_count"], 0)
        self.assertEqual(
            metadata["content_type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    def test_docx_upload_persists_extracted_content_without_calling_ai(self):
        self.login_user(self.student_email, "StudentPass123!")
        text = "Local DOCX text for the uploaded note."
        with app.app_context():
            subject = Subject.query.filter_by(
                branch_code="CSE", semester=1
            ).order_by(Subject.code).first()
            subject_code = subject.code.split("-", 1)[0]
        with patch(
            "app.upload_file",
            return_value=("notes/docx-test.docx", "https://storage.example/docx-test"),
        ), patch(
            "app.find_cached_content",
            return_value={"summary_text": None, "flashcards_json": None},
        ), patch("app.insert_note_record") as insert_record, \
                patch("app.create_pdf_url", return_value="https://storage.example/docx-test"), \
                patch("app.log_note_activity"), \
                patch("app.generate_summary") as generate_summary_mock, \
                patch("app.generate_flashcards") as generate_flashcards_mock:
            response = self.client.post(
                "/upload",
                data={
                    "title": "DOCX upload test",
                    "branch": "CSE",
                    "semester": "Sem 1",
                    "subject_code": subject_code,
                    "module_number": "Full Syllabus",
                    "resource_type": "Study Notes",
                    "file": (io.BytesIO(self.create_mock_docx(text)), "study-guide.docx"),
                },
                content_type="multipart/form-data",
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Document uploaded successfully!", response.data)
        self.assertIn(b"Summarize", response.data)
        self.assertIn(b"Flashcards", response.data)
        self.assertIn(b"Ask AI", response.data)
        self.assertIn(text, insert_record.call_args.args[2])
        self.assertEqual(
            insert_record.call_args.args[0].content_type,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        generate_summary_mock.assert_not_called()
        generate_flashcards_mock.assert_not_called()
        with app.app_context():
            db.session.delete(db.session.get(Note, insert_record.call_args.args[0].id))
            db.session.commit()

    def login_user(self, email, password):
        self.client.get("/logout")
        return self.client.post("/login", data={
            "email": email,
            "password": password
        }, follow_redirects=True)

    def test_01_homepage_and_branches_api(self):
        """Test landing page and curriculum branches API."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"NoteVault", resp.data)
        self.assertIn(b'class="home-hero"', resp.data)
        self.assertIn(b'action="/notes"', resp.data)
        self.assertIn(b'name="q"', resp.data)
        self.assertEqual(resp.data.count(b'class="home-action-card"'), 4)
        mobile_nav = resp.data.split(b'<nav class="mobile-bottom-nav"', 1)[1].split(
            b"</nav>", 1
        )[0]
        self.assertEqual(mobile_nav.count(b'<svg width="20" height="20"'), 5)
        self.assertIn(b'/static/css/style.css?v=6', resp.data)

        notes_resp = self.client.get("/notes?q=calculus")
        self.assertEqual(notes_resp.status_code, 302)

        css_resp = self.client.get("/static/css/style.css?v=6")
        self.assertEqual(css_resp.status_code, 200)
        self.assertIn(b".mobile-bottom-nav svg", css_resp.data)
        self.assertIn(b".desktop-nav-links", css_resp.data)
        self.assertIn(b"@media (min-width: 768px)", css_resp.data)
        self.assertIn(b"@media (max-width: 767px)", css_resp.data)
        self.assertIn(b"max-width: 20px !important", css_resp.data)
        self.assertIn(b"grid-template-columns: repeat(4, minmax(0, 1fr))", css_resp.data)
        self.assertIn(b"grid-template-columns: repeat(2, 1fr)", css_resp.data)

        api_resp = self.client.get("/api/curriculum/branches")
        self.assertEqual(api_resp.status_code, 200)
        branches = api_resp.get_json()
        self.assertEqual(len(branches), 7)
        codes = [b["code"] for b in branches]
        self.assertIn("CSE", codes)
        self.assertIn("AIML", codes)

    def test_02_curriculum_subjects_and_modules(self):
        """Test subjects and modules cascade API for RRCE First Year B.E."""
        # CSE Semester 1
        resp = self.client.get("/api/curriculum/subjects?branch=CSE&semester=1")
        self.assertEqual(resp.status_code, 200)
        subjects = resp.get_json()
        self.assertGreater(len(subjects), 0)

        # First subject's modules
        sub_id = subjects[0]["id"]
        mod_resp = self.client.get(f"/api/curriculum/modules?subject_id={sub_id}")
        self.assertEqual(mod_resp.status_code, 200)
        modules = mod_resp.get_json()
        self.assertEqual(len(modules), 5)  # Every course has 5 official modules
        self.assertEqual(modules[0]["module_number"], 1)

    def test_03_login_and_dashboard(self):
        """Test authentication and dashboard access."""
        resp = self.login_user(self.student_email, "StudentPass123!")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Test Student", resp.data)
        self.assertIn(b"STUDENT DASHBOARD", resp.data)

    def test_contributor_errors_do_not_break_home_or_dashboard(self):
        with patch(
            "app.get_top_contributors",
            side_effect=RuntimeError("Supabase unavailable"),
        ) as get_top_contributors:
            home_response = self.client.get("/")
            self.assertEqual(home_response.status_code, 200)
            self.assertNotIn(b"Top contributors", home_response.data)
            get_top_contributors.assert_not_called()

            self.login_user(self.student_email, "StudentPass123!")
            dashboard_response = self.client.get("/dashboard")

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertIn(b"Top contributors are temporarily unavailable.", dashboard_response.data)

    def test_dashboard_uses_signed_session_identity_when_user_lookup_fails(self):
        with self.client.session_transaction() as current_session:
            current_session["user_id"] = "987654321"
            current_session["email"] = "returning.student@example.edu"
            current_session["full_name"] = "Returning Student"
            current_session["branch"] = "CSE"
            current_session["semester"] = 2
            current_session["section"] = "A"

        with patch(
            "app.get_current_user",
            side_effect=RuntimeError("Local user database unavailable"),
        ):
            response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Hello, Returning Student!", response.data)
        self.assertIn(b"returning.student@example.edu", response.data)
        self.assertIn(b"<strong>CSE</strong> \xc2\xb7 Semester 2", response.data)

    def test_dashboard_renders_when_note_and_syllabus_queries_fail(self):
        self.login_user(self.student_email, "StudentPass123!")
        note_query = Mock()
        note_query.filter_by.side_effect = RuntimeError("Notes database unavailable")

        with app.app_context():
            with patch.object(Note, "query", new=note_query), patch(
                "app.syllabus_completion_for_user",
                side_effect=RuntimeError("Syllabus database unavailable"),
            ):
                response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Test Student", response.data)
        self.assertIn(b"0/0 modules", response.data)
        self.assertIn(b"You have not uploaded any notes yet.", response.data)

    def test_find_notes_renders_when_note_queries_fail(self):
        self.login_user(self.student_email, "StudentPass123!")
        note_query = Mock()
        note_query.filter_by.side_effect = RuntimeError("Notes database unavailable")
        note_query.filter.side_effect = RuntimeError("Notes database unavailable")

        with app.app_context(), patch.object(Note, "query", new=note_query):
            with self.assertLogs("app", level="ERROR"):
                response = self.client.get("/notes")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No matching materials yet", response.data)

    def test_syllabus_renders_when_subject_query_fails(self):
        with app.app_context():
            subject = Subject.query.filter_by(
                branch_code="CSE",
                semester=1,
            ).first()
            subject_code = subject.code.split("-", 1)[0]

        subject_query = Mock()
        subject_query.filter_by.side_effect = RuntimeError(
            "Syllabus database unavailable"
        )
        with app.app_context(), patch.object(Subject, "query", new=subject_query):
            with self.assertLogs("app", level="ERROR"):
                response = self.client.get(
                    f"/syllabus?branch=CSE&semester=1&subject_code={subject_code}"
                )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No syllabus data for this selection yet", response.data)

    def test_requests_form_uses_separate_responsive_rows(self):
        self.login_user(self.student_email, "StudentPass123!")
        response = self.client.get("/requests")

        self.assertEqual(response.status_code, 200)
        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = subject.code.rsplit("-", 1)[0]
        self.assertIn(b'class="request-grid request-grid-academic"', response.data)
        self.assertIn(b'class="request-grid request-grid-primary"', response.data)
        self.assertIn(b'<select id="requestSubject" name="subject_code"', response.data)
        self.assertIn(b"data-curriculum-subject-selects", response.data)
        self.assertIn(b"data-curriculum-subject-catalog", response.data)
        self.assertIn(b"curriculum_selects.js", response.data)
        self.assertIn(b'<select id="requestResourceType" name="resource_type"', response.data)
        self.assertIn(b'name="subject_code" class="form-control" required', response.data)
        self.assertIn(b'name="resource_type" class="form-control" required', response.data)
        self.assertIn(b"Choose a resource type", response.data)
        self.assertIn(
            b'<input type="text" id="requestDescription" name="description"',
            response.data,
        )
        self.assertNotIn(b"Data Structures Module 2 notes", response.data)
        self.assertNotIn(b"placeholder=\"e.g. BCS301\"", response.data)
        self.assertNotIn(b'name="title"', response.data)
        self.assertIn(subject_code.encode(), response.data)
        self.assertIn(subject.name.encode(), response.data)
        self.assertIn(b'class="request-form-actions"', response.data)

    def test_requests_post_generates_title_from_valid_dropdown_values(self):
        self.login_user(self.student_email, "StudentPass123!")
        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = subject.code.rsplit("-", 1)[0]

        payload = {
            "branch": "CSE",
            "semester": "Sem 1",
            "subject_code": subject_code,
            "module_number": "Module 2",
            "resource_type": "Complete Module Notes",
            "description": "Include worked examples.",
        }
        response = self.client.post("/requests", data=payload, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Your note request was posted.", response.data)

        generated_title = (
            f"Complete Module Notes - {subject_code} - Module 2"
        )
        with app.app_context():
            note_request = NoteRequest.query.filter_by(
                user_id=self.student_id,
                title=generated_title,
            ).first()
            self.assertIsNotNone(note_request)
            self.assertEqual(note_request.subject_code, subject_code)
            self.assertEqual(note_request.description, payload["description"])
            db.session.delete(note_request)
            db.session.commit()

    def test_non_list_contributor_result_uses_empty_fallback(self):
        with patch("app.get_top_contributors", return_value=None):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Top contributors are temporarily unavailable.", response.data)

    def test_04_pdf_validation_rejections(self):
        """Test rejection of non-PDF, corrupted PDF, and empty files."""
        self.login_user(self.student_email, "StudentPass123!")

        with app.app_context():
            sub = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = sub.code.split("-", 1)[0]

        # 1. Non-PDF file (.txt)
        data = {
            "title": "Invalid TXT Note",
            "branch": "CSE",
            "semester": "1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "notes",
            "file": (io.BytesIO(b"Just plain text pretending to be notes"), "test.txt")
        }
        resp = self.client.post("/upload", data=data, content_type="multipart/form-data")
        self.assertEqual(resp.status_code, 400)
        self.assertIn(b"Only PDF and DOCX documents are permitted", resp.data)

        # 2. Fake PDF (wrong magic bytes)
        fake_pdf_data = {
            "title": "Fake PDF Note",
            "branch": "CSE",
            "semester": "1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "notes",
            "file": (io.BytesIO(b"NOT A REAL PDF FILE HEADER"), "fake.pdf")
        }
        resp = self.client.post("/upload", data=fake_pdf_data, content_type="multipart/form-data")
        self.assertEqual(resp.status_code, 400)
        self.assertIn(b"Invalid file signature", resp.data)

    def test_05_valid_pdf_upload_reuses_cached_results_for_duplicates(self):
        """Identical uploads are saved and reuse previously generated study content."""
        self.login_user(self.student_email, "StudentPass123!")

        with app.app_context():
            sub = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = sub.code.split("-", 1)[0]

        pdf_bytes = self.create_mock_pdf("Module 1 Calculus Comprehensive")

        upload_data = {
            "title": "Module 1 Calculus Lecture Notes",
            "description": "Comprehensive class notes on polar curves, curvature and pedal equations.",
            "branch": "CSE",
            "semester": "1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "notes",
            "file": (io.BytesIO(pdf_bytes), "calculus_m1.pdf")
        }

        duplicate_data = {
            "title": "Another Student Uploading Same File",
            "description": "Reusing existing study content.",
            "branch": "CSE",
            "semester": "1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "notes",
            "file": (io.BytesIO(pdf_bytes), "duplicate_calculus.pdf")
        }
        cached_content = {
            "summary_text": "Cached calculus summary.",
            "flashcards_json": [{"front": "Question", "back": "Answer"}] * 8,
        }
        with patch(
            "app.upload_file",
            side_effect=[
                ("notes/first-note.pdf", "https://storage.example/first-note.pdf"),
                ("notes/second-note.pdf", "https://storage.example/second-note.pdf"),
            ],
        ), patch("app.find_cached_content", side_effect=[
            {"summary_text": None, "flashcards_json": None},
            cached_content,
        ]) as find_cache, patch("app.insert_note_record") as insert_record, \
                patch("app.create_pdf_url", return_value="https://storage.example/test-note.pdf"), \
                patch("app.log_note_activity") as log_activity:
            resp = self.client.post(
                "/upload",
                data=upload_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
            duplicate_response = self.client.post(
                "/upload",
                data=duplicate_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Document uploaded successfully!", resp.data)
        self.assertIn(b"Module 1 Calculus Lecture Notes", resp.data)
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertIn(b"Document uploaded successfully!", duplicate_response.data)
        self.assertEqual(find_cache.call_count, 2)
        self.assertEqual(insert_record.call_count, 2)
        self.assertEqual(insert_record.call_args_list[1].args[3], cached_content)
        self.assertEqual(log_activity.call_count, 2)
        self.assertEqual(log_activity.call_args.args[0], "UPLOADED")

    def test_06_ratings_system(self):
        """Test 5-star rating submission and integrity rules."""
        # 1. Login as teacher to rate the student's note
        self.login_user(self.teacher_email, "TeacherPass123!")

        with app.app_context():
            note = Note.query.filter_by(title="Module 1 Calculus Lecture Notes").first()
            self.assertIsNotNone(note)
            note_id = note.id

        # Teacher rates 5 stars
        rate_resp = self.client.post(f"/notes/rate/{note_id}", json={"score": 5})
        self.assertEqual(rate_resp.status_code, 200)
        res_data = rate_resp.get_json()
        self.assertTrue(res_data["success"])
        self.assertEqual(res_data["average_rating"], 5.0)
        self.assertEqual(res_data["rating_count"], 1)

        # 2. Switch back to student who uploaded it -> Attempting to rate own note must be blocked
        self.login_user(self.student_email, "StudentPass123!")
        own_rate_resp = self.client.post(f"/notes/rate/{note_id}", json={"score": 4})
        self.assertEqual(own_rate_resp.status_code, 400)
        own_res_data = own_rate_resp.get_json()
        self.assertIn("cannot rate your own uploaded notes", own_res_data["error"])

    def test_07_syllabus_explorer(self):
        """Test RRCE Syllabus Explorer with CIE & SEE details."""
        initial_resp = self.client.get("/syllabus")
        self.assertEqual(initial_resp.status_code, 200)
        self.assertIn(b"Choose a syllabus to get started", initial_resp.data)
        self.assertIn(b"data-strict-cascade", initial_resp.data)
        self.assertNotIn(
            b'<button type="button" class="tracker-module-select"',
            initial_resp.data,
        )

        with app.app_context():
            subject = Subject.query.filter_by(
                branch_code="CSE", semester=1
            ).order_by(Subject.code).first()
            subject_code = subject.code.split("-", 1)[0]

        resp = self.client.get(
            f"/syllabus?branch=CSE&semester=1&subject_code={subject_code}"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Continuous Internal Evaluation (CIE)", resp.data)
        self.assertIn(b"Semester End Examination (SEE)", resp.data)
        self.assertIn(b"Prescribed Textbooks", resp.data)
        self.assertNotIn(b'type="checkbox"', resp.data)
        self.assertNotIn(b"subject-progress-track", resp.data)
        self.assertIn(b'class="tracker-module-select"', resp.data)
        self.assertIn(b'aria-pressed="false"', resp.data)
        self.assertIn(b"Selected", resp.data)
        self.assertIn(b"Find Notes", resp.data)
        self.assertIn(b'name="subject_code"', resp.data)
        self.assertIn(b"data-curriculum-subject", resp.data)

    def test_mobile_filter_forms_start_without_selections(self):
        self.login_user(self.student_email, "StudentPass123!")

        notes_resp = self.client.get("/find-notes")
        self.assertEqual(notes_resp.status_code, 200)
        self.assertIn(b"Select branch", notes_resp.data)
        self.assertIn(b"Select sort order", notes_resp.data)
        self.assertNotIn(b'value="newest" selected', notes_resp.data)

        upload_resp = self.client.get("/upload")
        self.assertEqual(upload_resp.status_code, 200)
        self.assertIn(b"data-strict-cascade", upload_resp.data)
        self.assertIn(b"Select branch", upload_resp.data)
        self.assertIn(b"Select semester", upload_resp.data)
        self.assertIn(b"Select resource type", upload_resp.data)

    def test_08_edge_cases_and_bug_fixes(self):
        """Test invalid semester param handling and form/boundary rating inputs."""
        # Invalid semester query param should not crash (500)
        resp = self.client.get("/syllabus?branch=cse&semester=invalid")
        self.assertEqual(resp.status_code, 200)

        self.login_user(self.student_email, "StudentPass123!")
        find_resp = self.client.get("/find-notes?branch=cse&semester=notanumber")
        self.assertEqual(find_resp.status_code, 200)
        self.assertIn(b'name="subject_code"', find_resp.data)
        self.assertIn(b"data-curriculum-branch", find_resp.data)
        self.assertIn(b"data-curriculum-semester", find_resp.data)
        self.assertIn(b"data-curriculum-subject", find_resp.data)

        # Out-of-bounds score 0 should return clear range error, not 'required'
        self.login_user(self.teacher_email, "TeacherPass123!")
        with app.app_context():
            note = Note.query.filter_by(title="Module 1 Calculus Lecture Notes").first()
            note_id = note.id

        zero_resp = self.client.post(f"/notes/rate/{note_id}", json={"score": 0})
        self.assertEqual(zero_resp.status_code, 400)
        self.assertIn("between 1 and 5", zero_resp.get_json()["error"])

        # Form-encoded rating POST should also work
        form_resp = self.client.post(f"/notes/rate/{note_id}", data={"score": "4"})
        self.assertEqual(form_resp.status_code, 200)
        self.assertTrue(form_resp.get_json()["success"])
        with app.app_context():
            for test_note in Note.query.filter(
                Note.title.in_([
                    "Module 1 Calculus Lecture Notes",
                    "Another Student Uploading Same File",
                ])
            ).all():
                db.session.delete(test_note)
            db.session.commit()

    def test_09_upvote_scratchpad_and_syllabus_progress(self):
        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            test_user = User(
                full_name="Feature Test User",
                email="feature-user@example.invalid",
                password_hash="not-used",
                role="student",
                branch_code="CSE",
                semester=1,
            )
            db.session.add(test_user)
            db.session.flush()
            note = Note(
                title="Temporary feature test note",
                module_id=None,
                user_id=test_user.id,
                uploader_role="student",
                semester="Sem 1",
                branch="CSE",
                subject_code="BCS301",
                module_number="Module 1",
                resource_type="Study Notes",
                file_path="notes/feature-test.pdf",
                file_url="https://storage.example/feature-test.pdf",
                original_filename="feature-test.pdf",
                file_size=100,
                file_hash="d" * 64,
                page_count=1,
            )
            db.session.add(note)
            db.session.commit()
            test_user_id = test_user.id
            subject_code = subject.code
            note_id = note.id
            starting_upvotes = note.upvotes
            starting_downloads = note.downloads

        try:
            with self.client.session_transaction() as browser_session:
                browser_session["user_id"] = test_user_id
            download_response = Mock(content=self.create_mock_pdf())
            with patch("app.create_pdf_url", return_value="https://storage.example/feature-test.pdf"), \
                    patch("app.requests.get", return_value=download_response):
                downloaded = self.client.get(f"/notes/download/{note_id}")
            self.assertEqual(downloaded.status_code, 200)
            self.assertIn("attachment", downloaded.headers["Content-Disposition"])
            with app.app_context():
                self.assertEqual(db.session.get(Note, note_id).downloads, starting_downloads + 1)

            upvote = self.client.post(f"/notes/{note_id}/upvote", json={})
            self.assertEqual(upvote.status_code, 200)
            self.assertTrue(upvote.get_json()["upvoted"])
            self.assertEqual(upvote.get_json()["upvotes"], starting_upvotes + 1)

            remove_upvote = self.client.post(f"/notes/{note_id}/upvote", json={})
            self.assertEqual(remove_upvote.status_code, 200)
            self.assertFalse(remove_upvote.get_json()["upvoted"])
            self.assertEqual(remove_upvote.get_json()["upvotes"], starting_upvotes)

            saved = self.client.post(
                f"/notes/{note_id}/scratchpad",
                json={"content": "Review the key definitions."},
            )
            self.assertEqual(saved.status_code, 200)
            with app.app_context():
                personal_note = PersonalNote.query.filter_by(
                    user_id=test_user_id, note_id=note_id
                ).first()
                self.assertEqual(personal_note.content, "Review the key definitions.")

            progress = self.client.post(
                "/syllabus/toggle",
                json={"subject_code": subject_code, "module_number": "Module 1", "completed": True},
            )
            self.assertEqual(progress.status_code, 200)
            self.assertTrue(progress.get_json()["completed"])
        finally:
            with app.app_context():
                db.session.query(PersonalNote).filter_by(note_id=note_id).delete()
                db.session.query(SyllabusProgress).filter_by(
                    user_id=test_user_id, subject_code=subject_code
                ).delete()
                db.session.query(Note).filter_by(id=note_id).delete()
                db.session.delete(db.session.get(User, test_user_id))
                db.session.commit()

    def test_10_upload_fulfills_request_without_a_points_system(self):
        self.login_user(self.student_email, "StudentPass123!")
        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = subject.code.rsplit("-", 1)[0]
            note_request = NoteRequest(
                user_id=self.teacher_id,
                subject_code=subject_code,
                module_number="Module 1",
                branch="CSE",
                semester="Sem 1",
                title="Requested Module 1 material",
            )
            db.session.add(note_request)
            db.session.commit()
            request_id = note_request.id

        upload_data = {
            "title": "Requested Module 1 PDF",
            "description": "Test fulfillment",
            "branch": "CSE",
            "semester": "Sem 1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "Study Notes",
            "request_id": str(request_id),
            "file": (io.BytesIO(self.create_mock_pdf("Request fulfillment")), "requested.pdf"),
        }
        with patch("app.upload_file", return_value=("notes/requested-test.pdf", "https://storage.example/requested.pdf")), \
                patch("app.find_cached_content", return_value={"summary_text": None, "flashcards_json": None}), \
                patch("app.insert_note_record"), \
                patch("app.create_pdf_url", return_value="https://storage.example/requested.pdf"), \
                patch("app.log_note_activity") as log_activity:
            response = self.client.post(
                "/upload",
                data=upload_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Document uploaded successfully!", response.data)
        log_activity.assert_called_once()
        self.assertEqual(log_activity.call_args.args[0], "UPLOADED")
        with app.app_context():
            fulfilled_request = db.session.get(NoteRequest, request_id)
            uploaded_note = Note.query.filter_by(title="Requested Module 1 PDF").first()
            self.assertEqual(fulfilled_request.status, "fulfilled")
            self.assertEqual(fulfilled_request.fulfilled_note_id, uploaded_note.id)
            db.session.delete(fulfilled_request)
            db.session.delete(uploaded_note)
            db.session.commit()

    def test_11_summary_route_uses_cached_note_text(self):
        pdf_bytes = self.create_mock_pdf("AI revision content")
        with app.app_context():
            test_user = User(
                full_name="AI Route Test",
                email="ai-route-user@example.invalid",
                password_hash="not-used",
                role="student",
                branch_code="CSE",
                semester=1,
            )
            db.session.add(test_user)
            db.session.flush()
            note = Note(
                title="Temporary AI route note",
                module_id=None,
                user_id=test_user.id,
                uploader_role="student",
                semester="Sem 1",
                branch="CSE",
                subject_code="BCS301",
                module_number="Module 1",
                resource_type="Study Notes",
                file_path="notes/ai-route-test.pdf",
                file_url="https://storage.example/ai-route-test.pdf",
                original_filename="ai-route-test.pdf",
                file_size=len(pdf_bytes),
                file_hash="e" * 64,
                page_count=1,
            )
            db.session.add(note)
            db.session.commit()
            test_user_id, note_id = test_user.id, note.id

        try:
            with self.client.session_transaction() as browser_session:
                browser_session["user_id"] = test_user_id
            note_record = {
                "note_id": note_id,
                "file_hash": "e" * 64,
                "extracted_text": "Only this note's extracted content.",
                "summary_text": None,
                "flashcards_json": None,
            }
            with patch("app.get_note_record", return_value=note_record), \
                    patch("app.generate_summary", return_value="Cached summary result.") as summarize, \
                    patch("app.update_cached_content") as update_cache:
                response = self.client.post(f"/api/notes/{note_id}/summary")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.get_json(),
                {"summary": "Cached summary result.", "cached": False},
            )
            summarize.assert_called_once_with("Only this note's extracted content.")
            update_cache.assert_called_once_with(
                "e" * 64,
                "summary_text",
                "Cached summary result.",
            )
        finally:
            with app.app_context():
                db.session.query(Note).filter_by(id=note_id).delete()
                db.session.delete(db.session.get(User, test_user_id))
                db.session.commit()

    def test_summary_flashcards_and_ask_use_per_note_cache(self):
        with app.app_context():
            note = Note(
                title="AI cache behavior note",
                user_id=self.student_id,
                uploader_role="student",
                semester="Sem 1",
                branch="CSE",
                subject_code="BCS301",
                module_number="Module 1",
                resource_type="Study Notes",
                file_path="notes/ai-cache-test.pdf",
                original_filename="ai-cache-test.pdf",
                file_size=100,
                file_hash="f" * 64,
                page_count=1,
            )
            db.session.add(note)
            db.session.commit()
            note_id = note.id

        try:
            with self.client.session_transaction() as browser_session:
                browser_session["user_id"] = self.student_id
            record = {
                "note_id": note_id,
                "file_hash": "f" * 64,
                "extracted_text": "The specific note content.",
                "summary_text": "Saved summary.",
                "flashcards_json": [
                    {"front": f"Question {index}", "back": f"Answer {index}"}
                    for index in range(8)
                ],
            }
            with patch("app.get_note_record", return_value=record), \
                    patch("app.generate_summary") as generate_cached_summary, \
                    patch("app.generate_flashcards") as generate_cached_cards:
                summary_response = self.client.post(f"/api/notes/{note_id}/summary")
                flashcards_response = self.client.post(
                    f"/api/notes/{note_id}/flashcards"
                )
            self.assertEqual(summary_response.status_code, 200)
            self.assertEqual(
                summary_response.get_json(),
                {"summary": "Saved summary.", "cached": True},
            )
            self.assertEqual(flashcards_response.status_code, 200)
            self.assertEqual(
                flashcards_response.get_json(),
                {"flashcards": record["flashcards_json"], "cached": True},
            )
            generate_cached_summary.assert_not_called()
            generate_cached_cards.assert_not_called()

            with patch("app.get_note_record", return_value=record), \
                    patch("app.answer_question", return_value="Document-based answer.") as answer:
                ask_response = self.client.post(
                    f"/api/notes/{note_id}/ask",
                    json={
                        "question": "What is in this note?",
                        "history": [{"role": "user", "content": "Earlier question"}],
                    },
                )
            self.assertEqual(ask_response.status_code, 200)
            self.assertEqual(ask_response.get_json(), {"answer": "Document-based answer."})
            answer.assert_called_once_with(
                "The specific note content.",
                "What is in this note?",
                [{"role": "user", "content": "Earlier question"}],
            )
        finally:
            with app.app_context():
                db.session.query(Note).filter_by(id=note_id).delete()
                db.session.commit()

    def test_12_upload_form_uses_curriculum_subject_and_year_dropdowns(self):
        self.login_user(self.student_email, "StudentPass123!")
        response = self.client.get("/upload")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<select id="subjectCodeSelect" name="subject_code"', response.data)
        self.assertNotIn(b"Other / Custom Subject", response.data)
        self.assertNotIn(b'name="custom_subject_code"', response.data)
        self.assertIn(b"data-curriculum-subject-selects", response.data)
        self.assertIn(b'<select id="examYearSelect" name="exam_year"', response.data)
        for year in (b"2026", b"2025", b"2024", b"2023", b"2022"):
            self.assertIn(year, response.data)

        custom_response = self.client.post(
            "/upload",
            data={
                "title": "Custom subject test",
                "branch": "CSE",
                "semester": "Sem 1",
                "subject_code": "__custom__",
                "custom_subject_code": "CUSTOM301",
                "module_number": "Module 1",
                "resource_type": "PYQ Paper",
                "exam_year": "2025",
            },
        )
        self.assertEqual(custom_response.status_code, 200)
        self.assertIn(
            b"Select a subject from the chosen branch and semester.",
            custom_response.data,
        )

        with app.app_context():
            subject = Subject.query.filter_by(
                branch_code="CSE", semester=1
            ).order_by(Subject.code).first()
            valid_subject_code = subject.code.split("-", 1)[0]
        missing_file_response = self.client.post(
            "/upload",
            data={
                "title": "Dropdown subject test",
                "branch": "CSE",
                "semester": "Sem 1",
                "subject_code": valid_subject_code,
                "module_number": "Module 1",
                "resource_type": "Study Notes",
            },
        )
        self.assertEqual(missing_file_response.status_code, 200)
        self.assertIn(
            b"Please select a PDF or DOCX file to upload.",
            missing_file_response.data,
        )

        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).order_by(Subject.code).first()
            display_code = subject.code.split("-", 1)[0].encode()
            display_name = subject.name.encode()
        self.assertIn(display_code, response.data)
        self.assertIn(display_name, response.data)

    def test_13_supabase_upload_failure_rejects_upload_without_local_fallback(self):
        self.login_user(self.student_email, "StudentPass123!")
        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            subject_code = subject.code.rsplit("-", 1)[0]
            existing_local_files = set(os.listdir(app.config["UPLOAD_FOLDER"]))

        upload_data = {
            "title": "Temporary failed storage note",
            "branch": "CSE",
            "semester": "Sem 1",
            "subject_code": subject_code,
            "module_number": "Module 1",
            "resource_type": "Study Notes",
            "file": (io.BytesIO(self.create_mock_pdf("Local fallback")), "fallback.pdf"),
        }
        with patch("app.find_cached_content", return_value={"summary_text": None, "flashcards_json": None}), \
                patch("app.upload_file", side_effect=RuntimeError("bucket does not exist")):
            response = self.client.post(
                "/upload",
                data=upload_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b"Could not prepare the document in Supabase: bucket does not exist.",
            response.data,
        )

        with app.app_context():
            self.assertIsNone(Note.query.filter_by(title="Temporary failed storage note").first())
            self.assertEqual(set(os.listdir(app.config["UPLOAD_FOLDER"])), existing_local_files)

    def test_14_dashboard_owner_can_delete_note_without_deleting_supabase_file(self):
        with app.app_context():
            note = Note(
                title="Temporary delete-route note",
                module_id=None,
                user_id=self.student_id,
                uploader_role="student",
                semester="Sem 1",
                branch="CSE",
                subject_code="BCS301",
                module_number="Module 1",
                resource_type="Study Notes",
                file_path="notes/delete-route-test.pdf",
                file_url="https://storage.example/delete-route-test.pdf",
                original_filename="delete-route-test.pdf",
                file_size=128,
                file_hash="d" * 64,
                page_count=1,
            )
            db.session.add(note)
            db.session.flush()
            note_id = note.id
            rating = Rating(note_id=note_id, user_id=self.teacher_id, score=4)
            upvote = Upvote(note_id=note_id, user_id=self.teacher_id)
            personal_note = PersonalNote(
                note_id=note_id,
                user_id=self.teacher_id,
                content="Private revision text",
            )
            fulfilled_request = NoteRequest(
                user_id=self.teacher_id,
                subject_code="BCS301",
                module_number="Module 1",
                branch="CSE",
                semester="Sem 1",
                title="Delete-route test request",
                status="fulfilled",
                fulfilled_note_id=note_id,
            )
            db.session.add_all([rating, upvote, personal_note, fulfilled_request])
            db.session.commit()
            request_id = fulfilled_request.id

        try:
            logged_user_ids = []

            def capture_activity(action, note, logged_user):
                logged_user_ids.append(logged_user.id)

            with patch("app.log_note_activity", side_effect=capture_activity) as activity_log, \
                    patch("app.set_note_active") as set_active, \
                    patch("app.delete_pdf") as storage_delete:
                self.login_user(self.teacher_email, "TeacherPass123!")
                forbidden_response = self.client.post(
                    f"/notes/{note_id}/delete",
                    follow_redirects=True,
                )
                self.assertEqual(forbidden_response.status_code, 200)
                self.assertIn(b"You can only delete your own notes.", forbidden_response.data)
                activity_log.assert_not_called()

                self.login_user(self.student_email, "StudentPass123!")
                dashboard_response = self.client.get("/dashboard")
                self.assertIn(f'action="/notes/{note_id}/delete"'.encode(), dashboard_response.data)
                self.assertIn(b'style="display:inline;"', dashboard_response.data)
                self.assertIn(b"Delete this note from NoteVault?", dashboard_response.data)

                delete_response = self.client.post(
                    f"/notes/{note_id}/delete",
                    follow_redirects=True,
                )
                self.assertEqual(delete_response.status_code, 200)
                self.assertIn(
                    b"Note deleted from website (logged in Supabase).",
                    delete_response.data,
                )
                activity_log.assert_called_once()
                action, logged_note, _ = activity_log.call_args.args
                self.assertEqual(action, "DELETED")
                self.assertEqual(logged_note.id, note_id)
                self.assertEqual(logged_user_ids, [self.student_id])
                storage_delete.assert_not_called()
                set_active.assert_called_once_with(note_id, False)

            with app.app_context():
                self.assertIsNone(db.session.get(Note, note_id))
                self.assertEqual(Rating.query.filter_by(note_id=note_id).count(), 0)
                self.assertEqual(Upvote.query.filter_by(note_id=note_id).count(), 0)
                self.assertEqual(PersonalNote.query.filter_by(note_id=note_id).count(), 0)
                request_data = db.session.get(NoteRequest, request_id)
                self.assertIsNotNone(request_data)
                self.assertIsNone(request_data.fulfilled_note_id)
        finally:
            with app.app_context():
                request_data = db.session.get(NoteRequest, request_id)
                if request_data:
                    request_data.fulfilled_note_id = None
                    db.session.delete(request_data)
                remaining_note = db.session.get(Note, note_id)
                if remaining_note:
                    db.session.delete(remaining_note)
                db.session.commit()


class StudyGuideServiceTestCase(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_groq_client_is_none_when_api_key_is_missing(self):
        self.assertIsNone(get_groq_client())

    @patch.dict(os.environ, {"GROQ_API_KEY": "test-groq-key"}, clear=True)
    def test_groq_client_uses_configured_api_key(self):
        client = get_groq_client()
        try:
            self.assertEqual(
                client.headers["Authorization"],
                "Bearer test-groq-key",
            )
        finally:
            client.close()

    @patch.dict(os.environ, {
        "GROQ_API_KEY": "test-groq-key",
        "GEMINI_API_KEY": "test-gemini-key",
    }, clear=True)
    @patch("services.ai_service.requests.post")
    def test_provider_fallback_returns_normalized_json(self, post):
        rate_limited = Mock()
        rate_limited.raise_for_status.side_effect = requests.HTTPError(
            response=Mock(status_code=429)
        )
        gemini_response = Mock()
        gemini_response.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "flashcards": [
                                {"front": f"Question {index}", "back": f"Answer {index}"}
                                for index in range(1, 9)
                            ],
                        })
                    }]
                }
            }]
        }
        post.side_effect = [rate_limited, gemini_response]

        flashcards = generate_flashcards("Course source text")

        self.assertEqual(len(flashcards), 8)
        self.assertEqual(flashcards[0], {"front": "Question 1", "back": "Answer 1"})
        self.assertEqual(post.call_count, 2)

    @patch.dict(os.environ, {}, clear=True)
    @patch("services.ai_service.requests.post")
    def test_missing_keys_do_not_make_requests(self, post):
        with self.assertRaises(AIServiceUnavailable):
            generate_summary("Course source text")
        post.assert_not_called()


class NoteRepositoryTestCase(unittest.TestCase):
    def test_top_contributors_returns_empty_list_when_cache_is_empty(self):
        import services.note_repository as note_repository

        fake_client = Mock()
        query = fake_client.table.return_value.select.return_value
        query.eq.return_value.range.return_value.execute.return_value.data = []
        with patch("services.note_repository._client", return_value=fake_client):
            self.assertEqual(note_repository.top_contributors(), [])

    def test_top_contributors_rank_active_note_rows_by_count(self):
        import services.note_repository as note_repository

        fake_client = Mock()
        query = fake_client.table.return_value.select.return_value
        query.eq.return_value.range.return_value.execute.return_value.data = [
            {"uploader_name": "Ari", "uploader_email": "ari@example.invalid"},
            {"uploader_name": "Sam", "uploader_email": "sam@example.invalid"},
            {"uploader_name": "Ari", "uploader_email": "ARI@example.invalid"},
            {"uploader_name": "Ari", "uploader_email": "ari@example.invalid"},
        ]
        with patch("services.note_repository._client", return_value=fake_client):
            contributors = note_repository.top_contributors()

        self.assertEqual(
            contributors,
            [
                {
                    "name": "Ari",
                    "email": "ari@example.invalid",
                    "upload_count": 3,
                },
                {
                    "name": "Sam",
                    "email": "sam@example.invalid",
                    "upload_count": 1,
                },
            ],
        )
        fake_client.table.assert_called_once_with("note_ai_cache")
        query.eq.assert_called_once_with("is_active", True)


class StorageServiceTestCase(unittest.TestCase):
    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://storage.example",
            "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
        },
        clear=True,
    )
    @patch("services.storage_service.create_client")
    def test_missing_bucket_is_created_public_with_service_key_fallback(self, create_client):
        fake_client = Mock()
        fake_client.storage.list_buckets.return_value = []
        fake_bucket = fake_client.storage.from_.return_value
        fake_bucket.create_signed_url.return_value = {"signedURL": "https://storage.example/signed"}
        create_client.return_value = fake_client
        storage_service._client.cache_clear()

        try:
            object_path, signed_url = storage_service.upload_pdf(b"%PDF-test")
        finally:
            storage_service._client.cache_clear()

        create_client.assert_called_once_with(
            "https://storage.example",
            "test-service-role-key",
        )
        fake_client.storage.create_bucket.assert_called_once_with(
            "study-materials",
            options={"public": True},
        )
        fake_bucket.upload.assert_called_once()
        self.assertTrue(object_path.startswith("notes/"))
        self.assertEqual(signed_url, "https://storage.example/signed")

    def test_log_note_activity_inserts_requested_metadata(self):
        note = Mock(
            id=17,
            title="Vector Calculus Notes",
            subject_code="B25MCS101",
            branch="CSE",
            semester="Sem 1",
            module_number="Module 2",
            file_path="notes/vector-calculus.pdf",
            file_url="https://storage.example/signed",
        )
        user = Mock(id=5, full_name="Test Student", email="student@example.invalid")
        user.name = None
        user.username = None
        fake_supabase = Mock()

        with patch("services.storage_service._client", return_value=fake_supabase), \
                patch("builtins.print") as terminal_print:
            storage_service.log_note_activity("UPLOADED", note, user)

        self.assertEqual(terminal_print.call_args.args[0], "SUPABASE LOG SUCCESS:")
        fake_supabase.table.assert_called_once_with("note_activity_logs")
        fake_supabase.table.return_value.insert.assert_called_once_with({
            "action": "UPLOADED",
            "status": "VISIBLE",
            "note_id": 17,
            "note_title": "Vector Calculus Notes",
            "subject_code": "B25MCS101",
            "branch": "CSE",
            "semester": "Sem 1",
            "module": "Module 2",
            "file_path": "notes/vector-calculus.pdf",
            "file_url": "https://storage.example/signed",
            "user_id": 5,
            "user_name": "Test Student",
            "user_email": "student@example.invalid",
        })
        fake_supabase.table.return_value.insert.return_value.execute.assert_called_once_with()

    def test_log_note_activity_marks_deleted_notes_deleted(self):
        fake_supabase = Mock()
        with patch("services.storage_service._client", return_value=fake_supabase):
            storage_service.log_note_activity(
                "DELETED",
                Mock(
                    id=19,
                    title="Removed note",
                    subject_code="BCS301",
                    branch="CSE",
                    semester="Sem 1",
                    module_number="Module 1",
                    file_path="notes/removed.pdf",
                    file_url="https://storage.example/removed",
                ),
                Mock(id=5, full_name="Test Student", email="student@example.invalid"),
            )

        payload = fake_supabase.table.return_value.insert.call_args.args[0]
        self.assertEqual(payload["action"], "DELETED")
        self.assertEqual(payload["status"], "DELETED")

    def test_log_note_activity_swallows_supabase_errors(self):
        fake_supabase = Mock()
        fake_supabase.table.side_effect = RuntimeError("Activity table unavailable")

        with patch("services.storage_service._client", return_value=fake_supabase), \
                patch("builtins.print") as terminal_print:
            with self.assertLogs("services.storage_service", level="ERROR"):
                storage_service.log_note_activity(
                    "DELETED",
                    Mock(id=19),
                    Mock(id=5),
                )
        self.assertEqual(
            terminal_print.call_args_list[-1].args,
                    ("SUPABASE LOG ERROR:", "RuntimeError('Activity table unavailable')"),
        )


if __name__ == "__main__":
    unittest.main()
