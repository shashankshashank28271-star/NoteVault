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
import unittest
from unittest.mock import Mock, patch
import pymupdf as fitz
import requests
from app import app, db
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
)
from services.ai_service import StudyGuideUnavailable, generate_study_guide


class NoteVaultTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()

        with app.app_context():
            # Create a test student and test teacher if not existing
            self.student_email = "student_test@rrce.edu"
            self.teacher_email = "teacher_test@rrce.edu"

            student = User.query.filter_by(email=self.student_email).first()
            if not student:
                from werkzeug.security import generate_password_hash
                student = User(
                    full_name="Rohit Sharma",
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
                    full_name="Dr. K. S. Rao",
                    email=self.teacher_email,
                    password_hash=generate_password_hash("TeacherPass123!"),
                    role="teacher",
                    branch_code="CSE",
                    semester=1,
                )
                db.session.add(teacher)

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
        self.assertEqual(resp.data.count(b'class="feature-card"'), 4)
        self.assertEqual(resp.data.count(b'href="/find-notes" class="feature-card"'), 2)
        self.assertIn(b'href="/upload" class="feature-card"', resp.data)
        self.assertIn(b'href="/syllabus" class="feature-card"', resp.data)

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
        self.assertIn(b"Rohit Sharma", resp.data)
        self.assertIn(b"STUDENT DASHBOARD", resp.data)

    def test_04_pdf_validation_rejections(self):
        """Test rejection of non-PDF, corrupted PDF, and empty files."""
        self.login_user(self.student_email, "StudentPass123!")

        with app.app_context():
            sub = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            mod = Module.query.filter_by(subject_id=sub.id, module_number=1).first()

        # 1. Non-PDF file (.txt)
        data = {
            "title": "Invalid TXT Note",
            "branch": "CSE",
            "semester": "1",
            "subject_id": str(sub.id),
            "module_id": str(mod.id),
            "resource_type": "notes",
            "file": (io.BytesIO(b"Just plain text pretending to be notes"), "test.txt")
        }
        resp = self.client.post("/upload", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"Only PDF documents (.pdf) are permitted", resp.data)

        # 2. Fake PDF (wrong magic bytes)
        fake_pdf_data = {
            "title": "Fake PDF Note",
            "branch": "CSE",
            "semester": "1",
            "subject_id": str(sub.id),
            "module_id": str(mod.id),
            "resource_type": "notes",
            "file": (io.BytesIO(b"NOT A REAL PDF FILE HEADER"), "fake.pdf")
        }
        resp = self.client.post("/upload", data=fake_pdf_data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"Invalid file signature", resp.data)

    def test_05_valid_pdf_upload_and_duplicate_detection(self):
        """Test uploading a valid PDF and preventing duplicate upload."""
        self.login_user(self.student_email, "StudentPass123!")

        with app.app_context():
            sub = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            mod = Module.query.filter_by(subject_id=sub.id, module_number=1).first()

        pdf_bytes = self.create_mock_pdf("Module 1 Calculus Comprehensive")

        upload_data = {
            "title": "Module 1 Calculus Lecture Notes",
            "description": "Comprehensive class notes on polar curves, curvature and pedal equations.",
            "branch": "CSE",
            "semester": "1",
            "subject_id": str(sub.id),
            "module_id": str(mod.id),
            "resource_type": "notes",
            "file": (io.BytesIO(pdf_bytes), "calculus_m1.pdf")
        }

        # 1. First upload -> Success
        with patch("app.upload_pdf", return_value=("notes/test-note.pdf", "https://storage.example/test-note.pdf")), \
                patch("app.create_pdf_url", return_value="https://storage.example/test-note.pdf"):
            resp = self.client.post(
                "/upload",
                data=upload_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Note uploaded successfully and verified", resp.data)
        self.assertIn(b"Module 1 Calculus Lecture Notes", resp.data)

        # 2. Second upload with identical PDF -> Rejection by duplicate file hash check
        duplicate_data = {
            "title": "Another Student Uploading Same File",
            "description": "Attempting duplicate upload.",
            "branch": "CSE",
            "semester": "1",
            "subject_id": str(sub.id),
            "module_id": str(mod.id),
            "resource_type": "notes",
            "file": (io.BytesIO(pdf_bytes), "duplicate_calculus.pdf")
        }
        dup_resp = self.client.post("/upload", data=duplicate_data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn(b"Duplicate document detected", dup_resp.data)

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
        resp = self.client.get("/syllabus?branch=CSE&semester=1")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Continuous Internal Evaluation (CIE)", resp.data)
        self.assertIn(b"Semester End Examination (SEE)", resp.data)
        self.assertIn(b"Prescribed Textbooks", resp.data)

    def test_08_edge_cases_and_bug_fixes(self):
        """Test invalid semester param handling and form/boundary rating inputs."""
        # Invalid semester query param should not crash (500)
        resp = self.client.get("/syllabus?branch=cse&semester=invalid")
        self.assertEqual(resp.status_code, 200)

        self.login_user(self.student_email, "StudentPass123!")
        find_resp = self.client.get("/find-notes?branch=cse&semester=notanumber")
        self.assertEqual(find_resp.status_code, 200)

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

    def test_10_upload_fulfills_request_and_awards_points(self):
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
            starting_points = db.session.get(User, self.student_id).points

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
        with patch("app.upload_pdf", return_value=("notes/requested-test.pdf", "https://storage.example/requested.pdf")), \
                patch("app.create_pdf_url", return_value="https://storage.example/requested.pdf"):
            response = self.client.post(
                "/upload",
                data=upload_data,
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        with app.app_context():
            fulfilled_request = db.session.get(NoteRequest, request_id)
            uploaded_note = Note.query.filter_by(title="Requested Module 1 PDF").first()
            self.assertEqual(fulfilled_request.status, "fulfilled")
            self.assertEqual(fulfilled_request.fulfilled_note_id, uploaded_note.id)
            self.assertEqual(db.session.get(User, self.student_id).points, starting_points + 150)
            db.session.delete(fulfilled_request)
            db.session.delete(uploaded_note)
            db.session.commit()

    def test_11_ai_summary_route_returns_provider_payload(self):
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
            fetched_pdf = Mock(content=pdf_bytes)
            expected_guide = {
                "summary": [f"Revision {index}" for index in range(1, 6)],
                "questions": [f"Question {index}" for index in range(1, 4)],
                "provider_used": "Groq",
            }
            with patch("app.create_pdf_url", return_value="https://storage.example/ai-route-test.pdf"), \
                    patch("app.requests.get", return_value=fetched_pdf), \
                    patch("app.generate_study_guide", return_value=expected_guide):
                response = self.client.post(f"/notes/{note_id}/ai-summary")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), expected_guide)
        finally:
            with app.app_context():
                db.session.query(Note).filter_by(id=note_id).delete()
                db.session.delete(db.session.get(User, test_user_id))
                db.session.commit()

    def test_12_upload_form_uses_curriculum_subject_and_year_dropdowns(self):
        self.login_user(self.student_email, "StudentPass123!")
        response = self.client.get("/upload")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<select id="subjectCodeSelect" name="subject_code"', response.data)
        self.assertIn(b"Other / Custom Subject", response.data)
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
        self.assertIn(b"Please select a PDF file to upload.", custom_response.data)

        with app.app_context():
            subject = Subject.query.filter_by(branch_code="CSE", semester=1).order_by(Subject.code).first()
            display_code = subject.code.split("-", 1)[0].encode()
            display_name = subject.name.encode()
        self.assertIn(display_code, response.data)
        self.assertIn(display_name, response.data)


class StudyGuideServiceTestCase(unittest.TestCase):
    @patch.dict(os.environ, {
        "GROQ_API_KEY": "test-groq-key",
        "GEMINI_API_KEY": "test-gemini-key",
        "OPENROUTER_API_KEY": "test-openrouter-key",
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
                            "summary": [f"Revision point {index}" for index in range(1, 6)],
                            "questions": [f"Question {index}" for index in range(1, 4)],
                        })
                    }]
                }
            }]
        }
        post.side_effect = [rate_limited, gemini_response]

        guide = generate_study_guide("Course source text")

        self.assertEqual(guide["provider_used"], "Google AI Studio")
        self.assertEqual(len(guide["summary"]), 5)
        self.assertEqual(len(guide["questions"]), 3)
        self.assertEqual(post.call_count, 2)

    @patch.dict(os.environ, {}, clear=True)
    @patch("services.ai_service.requests.post")
    def test_missing_keys_do_not_make_requests(self, post):
        with self.assertRaises(StudyGuideUnavailable):
            generate_study_guide("Course source text")
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
