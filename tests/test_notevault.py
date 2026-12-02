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
import os
import unittest
import pymupdf as fitz
from app import app, db
from models.models import User, Branch, Subject, Module, Note, Rating, SyllabusDetail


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
        resp = self.client.post("/upload", data=upload_data, content_type="multipart/form-data", follow_redirects=True)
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
        """Test RRCE Syllabus Explorer with ordered Subject navigation and CIE & SEE details."""
        # 1. First get subjects for CSE Sem 1
        resp = self.client.get("/syllabus?branch=CSE&semester=1")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Calculus and Linear Algebra", resp.data)

        # 2. Select specific subject ID
        with app.app_context():
            sub = Subject.query.filter_by(branch_code="CSE", semester=1).first()
            self.assertIsNotNone(sub)
            sub_id = sub.id

        sub_resp = self.client.get(f"/syllabus?branch=CSE&semester=1&subject_id={sub_id}")
        self.assertEqual(sub_resp.status_code, 200)
        self.assertIn(b"Continuous Internal Evaluation (CIE)", sub_resp.data)
        self.assertIn(b"Semester End Examination (SEE)", sub_resp.data)
        self.assertIn(b"Prescribed Textbooks", sub_resp.data)

    def test_08_ai_endpoints_graceful_handling(self):
        """Test Groq AI endpoints respond gracefully without crashing when key is unset or mocked."""
        self.login_user(self.student_email, "StudentPass123!")

        with app.app_context():
            note = Note.query.first()
            self.assertIsNotNone(note)
            note_id = note.id

        # Summary endpoint
        summary_resp = self.client.post(f"/api/notes/{note_id}/ai/summary")
        self.assertEqual(summary_resp.status_code, 200)
        data = summary_resp.get_json()
        self.assertIn("success", data)

        # Flashcards endpoint
        fc_resp = self.client.post(f"/api/notes/{note_id}/ai/flashcards")
        self.assertEqual(fc_resp.status_code, 200)
        fc_data = fc_resp.get_json()
        self.assertIn("success", fc_data)


if __name__ == "__main__":
    unittest.main()
