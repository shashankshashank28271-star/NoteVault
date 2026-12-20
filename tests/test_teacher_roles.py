from http.cookies import SimpleCookie
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class TeacherRoleTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def authenticate(self):
        with self.client.session_transaction() as browser_session:
            browser_session.update({
                "user_id": "teacher-user",
                "email": "teacher@example.com",
                "logged_in": True,
            })

    def test_role_toggles_are_available_on_login_and_register(self):
        login = self.client.get("/login").get_data(as_text=True)
        register = self.client.get("/register").get_data(as_text=True)

        self.assertIn('data-role-choice="student"', login)
        self.assertIn('data-role-choice="teacher"', login)
        self.assertIn('data-role-choice="student"', register)
        self.assertIn('data-role-choice="teacher"', register)
        self.assertIn("Department / Branch (optional)", register)
        self.assertIn("Designation (optional)", register)

    def test_signed_identity_restoration_preserves_teacher_role(self):
        with app_module.app.test_request_context():
            app_module.session["role"] = "teacher"
            app_module.session["designation"] = "Professor"
            response = app_module.app.make_response("")
            app_module.set_signed_identity_cookies(
                response,
                "teacher-user",
                "teacher@example.com",
                "Ada Faculty",
            )
            cookie = SimpleCookie()
            for value in response.headers.getlist("Set-Cookie"):
                cookie.load(value)
            cookie_header = "; ".join(
                f"{name}={morsel.value}" for name, morsel in cookie.items()
            )

        with app_module.app.test_request_context(
            headers={"Cookie": cookie_header}
        ):
            identity = app_module.signed_identity_from_cookies()
            app_module.restore_pending_identity(
                identity["user_id"],
                identity["email"],
                identity["full_name"],
                identity["role"],
                identity["designation"],
            )
            self.assertEqual(app_module.session["role"], "teacher")
            self.assertEqual(app_module.session["designation"], "Professor")

    def test_login_rejects_a_role_tab_that_does_not_match_saved_profile(self):
        auth_response = {
            "user": {
                "id": "auth-user-1",
                "email": "student@example.com",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "user_metadata": {"role": "student"},
            },
            "session": {"access_token": "access", "refresh_token": "refresh"},
        }
        with (
            patch.object(app_module, "consume_rate_limit", return_value=None),
            patch.object(app_module, "sign_in_with_password", return_value=auth_response),
            patch.object(app_module, "get_user_profile", return_value={
                "role": "student",
                "branch": "CSE",
                "semester": 1,
            }),
        ):
            response = self.client.post(
                "/login",
                data={
                    "email": "student@example.com",
                    "password": "valid-password",
                    "role": "teacher",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"registered as a Student", response.data)

    def test_teacher_login_restores_saved_role_and_starts_device_lock(self):
        auth_response = {
            "user": {
                "id": "teacher-user",
                "email": "teacher@example.com",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "user_metadata": {"role": "teacher"},
            },
            "session": {"access_token": "access", "refresh_token": "refresh"},
        }
        teacher = SimpleNamespace(
            id=8,
            full_name="Ada Faculty",
            branch_code="CSE",
            semester=3,
            academic_year="2nd Year",
            role="teacher",
            designation="Professor",
            gender="boy",
        )
        with (
            patch.object(app_module, "consume_rate_limit", return_value=None),
            patch.object(app_module, "sign_in_with_password", return_value=auth_response),
            patch.object(app_module, "get_user_profile", return_value={
                "role": None,
                "branch": None,
                "semester": 3,
                "full_name": "Ada Faculty",
            }),
            patch.object(app_module, "_local_user_from_profile", return_value=teacher),
            patch.object(app_module, "persist_device_session", return_value=True) as persist_lock,
            patch.object(app_module, "log_user_activity") as log_activity,
        ):
            response = self.client.post(
                "/login",
                data={
                    "email": "teacher@example.com",
                    "password": "valid-password",
                    "role": "teacher",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        persist_lock.assert_called_once()
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["role"], "teacher")
        log_activity.assert_called_once_with(
            {
                "user_id": "teacher-user",
                "email": "teacher@example.com",
                "full_name": "Ada Faculty",
                "role": "teacher",
            },
            "login",
            "Authenticated sign-in",
        )

    def test_google_oauth_restores_teacher_role_from_saved_profile(self):
        auth_response = {
            "user": {
                "id": "teacher-user",
                "email": "teacher@example.com",
                "email_confirmed_at": "2026-01-01T00:00:00Z",
                "user_metadata": {},
            },
            "session": {"access_token": "access", "refresh_token": "refresh"},
        }
        teacher = SimpleNamespace(
            id=8,
            full_name="Ada Faculty",
            branch_code="CSE",
            semester=3,
            academic_year="2nd Year",
            role="teacher",
            designation="Professor",
            gender="boy",
        )
        with (
            patch.object(app_module, "exchange_oauth_code", return_value=auth_response),
            patch.object(app_module, "get_user_profile", return_value={
                "role": "teacher",
                "branch": "CSE",
                "semester": 3,
                "full_name": "Ada Faculty",
            }),
            patch.object(app_module, "_local_user_from_profile", return_value=teacher),
            patch.object(app_module, "persist_device_session", return_value=True),
            patch.object(app_module, "log_user_activity") as log_activity,
        ):
            response = self.client.get("/auth/callback?code=oauth-code")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["role"], "teacher")
        log_activity.assert_called_once_with(
            {
                "user_id": "teacher-user",
                "email": "teacher@example.com",
                "full_name": "Ada Faculty",
                "role": "teacher",
            },
            "login",
            "Authenticated sign-in",
        )

    def test_signup_passes_selected_teacher_role_to_supabase(self):
        with (
            patch.object(app_module, "consume_rate_limit", return_value=None),
            patch.object(app_module, "sign_up_with_password") as sign_up,
        ):
            response = self.client.post(
                "/signup",
                data={
                    "email": "teacher@example.com",
                    "password": "ValidPassword1!",
                    "confirm_password": "ValidPassword1!",
                    "full_name": "Ada Faculty",
                    "role": "teacher",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertEqual(sign_up.call_args.args[3], "teacher")

    def test_teacher_moderation_is_branch_scoped_and_logs_updates(self):
        self.authenticate()
        note = SimpleNamespace(
            id=24,
            uploader_role="student",
            branch="CV",
            is_teacher_verified=False,
            is_pinned=False,
        )
        teacher = SimpleNamespace(id=8, role="teacher", branch_code="CE")
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module.db.session, "commit") as commit,
                patch.object(app_module, "log_note_activity") as log_activity,
            ):
                response = self.client.post(
                    "/notes/24/moderate",
                    data={"action": "verify"},
                )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(note.is_teacher_verified)
        commit.assert_called_once()
        log_activity.assert_called_once_with("TEACHER_VERIFIED", note, teacher)

    def test_teacher_cannot_moderate_a_note_outside_their_branch(self):
        self.authenticate()
        note = SimpleNamespace(
            id=24,
            uploader_role="student",
            branch="AIML",
            is_teacher_verified=False,
            is_pinned=False,
        )
        teacher = SimpleNamespace(id=8, role="teacher", branch_code="CE")
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module.db.session, "get", return_value=note),
            ):
                response = self.client.post(
                    "/notes/24/moderate",
                    data={"action": "pin"},
                )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(note.is_pinned)

    def test_teacher_can_post_a_branch_and_semester_announcement(self):
        self.authenticate()
        teacher = SimpleNamespace(id=8, role="teacher", branch_code="CSE")
        saved = []
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module.db.session, "add", side_effect=saved.append),
                patch.object(app_module.db.session, "commit"),
            ):
                response = self.client.post(
                    "/announcements",
                    data={
                        "branch": "CSE",
                        "semester": "Sem 3",
                        "message": "Module 3 Quiz on Friday.",
                    },
                )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].branch, "CSE")
        self.assertEqual(saved[0].semester, "Sem 3")
        self.assertEqual(saved[0].message, "Module 3 Quiz on Friday.")

    def test_student_cannot_post_teacher_announcements(self):
        self.authenticate()
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "get_current_user",
                return_value=SimpleNamespace(id=3, role="student"),
            ):
                response = self.client.post(
                    "/announcements",
                    data={
                        "branch": "CSE",
                        "semester": "Sem 3",
                        "message": "Class notice",
                    },
                )

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_verify_or_pin_notes(self):
        self.authenticate()
        note = SimpleNamespace(
            id=24,
            uploader_role="student",
            branch="CSE",
            is_teacher_verified=False,
            is_pinned=False,
        )
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=3, role="student", branch_code="CSE"),
                ),
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/notes/24/moderate",
                    data={"action": "verify"},
                )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(note.is_teacher_verified)
        self.assertFalse(note.is_pinned)
        commit.assert_not_called()

    def test_student_cannot_delete_another_users_note_as_moderation(self):
        self.authenticate()
        note = SimpleNamespace(id=24, uploader_role="student", user_id=8)
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=3, role="student", branch_code="CSE"),
                ),
                patch.object(app_module.db, "get_or_404", return_value=note),
                patch.object(app_module.db.session, "delete") as delete,
            ):
                response = self.client.post("/notes/24/delete")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        delete.assert_not_called()

    def test_teacher_can_delete_a_student_note_in_their_branch(self):
        self.authenticate()
        note = SimpleNamespace(
            id=24,
            title="Class notes",
            uploader_role="student",
            user_id=12,
            branch="CSE",
            file_path="notes/study.pdf",
            requests_fulfilled=[],
        )
        teacher = SimpleNamespace(id=8, role="teacher", branch_code="CSE")
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module.db, "get_or_404", return_value=note),
                patch.object(app_module, "set_note_active") as set_active,
                patch.object(app_module, "log_note_activity") as log_activity,
                patch.object(app_module, "log_user_activity") as log_user_activity,
                patch.object(app_module.db.session, "delete") as delete,
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "delete_pdf"),
            ):
                response = self.client.post("/notes/24/delete")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/notes")
        set_active.assert_called_once_with(24, False)
        log_activity.assert_called_once_with(
            "TEACHER_MODERATED_DELETE",
            note,
            teacher,
        )
        log_user_activity.assert_called_once_with(
            teacher,
            "delete_note",
            note.title,
        )
        delete.assert_called_once_with(note)

    def test_teacher_dashboard_renders_teacher_stats_and_announcement_form(self):
        self.authenticate()
        teacher = SimpleNamespace(
            id=8,
            auth_user_id="teacher-user",
            full_name="Ada Faculty",
            email="teacher@example.com",
            role="teacher",
            branch_code="CSE",
            semester=3,
            designation="Professor",
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module, "get_user_profile", return_value=None),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "contributor_data", return_value=([], None)),
                patch.object(app_module, "get_contributor_rating_summaries", return_value={}),
                patch.object(app_module, "list_open_note_requests", return_value=[]),
            ):
                response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for label in (
            "Notes Published",
            "Verified Student Notes",
            "Open Note Requests",
            "Student Views / Downloads",
            "Post an announcement",
        ):
            self.assertIn(label, html)
        self.assertNotIn("<strong>My Uploads</strong>", html)

    def test_teacher_upload_is_tagged_as_a_verified_faculty_note(self):
        self.authenticate()
        teacher = SimpleNamespace(
            id=8,
            full_name="Ada Faculty",
            email="teacher@example.com",
            role="teacher",
        )
        catalog = {
            "CSE": {
                "Sem 3": [{
                    "code": "CS301",
                    "name": "Systems",
                    "modules": [{"number": 1, "title": "Introduction"}],
                }]
            }
        }
        subject_query = SimpleNamespace(
            filter_by=lambda **filters: SimpleNamespace(
                all=lambda: [SimpleNamespace(id=12, code="CS301", branch_code="CSE")]
            )
        )
        module_query = SimpleNamespace(
            filter_by=lambda **filters: SimpleNamespace(
                first=lambda: SimpleNamespace(id=7)
            )
        )
        note_query = SimpleNamespace(
            filter_by=lambda **filters: SimpleNamespace(first=lambda: None)
        )
        storage_path = f"notes/{'b' * 32}.pdf"
        metadata = {
            "original_filename": "systems.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
            "file_hash": "e" * 64,
            "page_count": 1,
            "extracted_text": "Systems notes",
        }
        cached_content = {"summary_text": None, "flashcards_json": None}
        added = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module, "curriculum_subject_catalog", return_value=catalog),
                patch.object(app_module, "consume_rate_limit", return_value=None),
                patch.object(app_module, "subject_choices_for", return_value=catalog["CSE"]["Sem 3"]),
                patch.object(app_module.Subject, "query", subject_query),
                patch.object(app_module.Module, "query", module_query),
                patch.object(app_module.Note, "query", note_query),
                patch.object(app_module, "verify_note_upload", return_value=storage_path),
                patch.object(app_module, "extract_document_text", return_value=metadata),
                patch.object(app_module, "find_cached_content", return_value=cached_content),
                patch.object(app_module, "create_pdf_url", return_value="https://example.test/file.pdf"),
                patch.object(app_module, "insert_note_record"),
                patch.object(app_module, "fulfill_matching_note_requests"),
                patch.object(app_module, "log_note_activity"),
                patch.object(app_module, "log_user_activity") as log_user_activity,
                patch.object(
                    app_module.NoteRequest,
                    "query",
                    Mock(filter_by=Mock(return_value=Mock(all=Mock(return_value=[])))),
                ),
                patch.object(app_module.db.session, "add", side_effect=added.append),
                patch.object(
                    app_module.db.session,
                    "flush",
                    side_effect=lambda: setattr(added[-1], "id", 91),
                ),
                patch.object(app_module.db.session, "commit"),
            ):
                response = self.client.post(
                    "/upload",
                    data={
                        "branch": "CSE",
                        "semester": "3",
                        "subject_code": "CS301",
                        "module_number": "Module 1",
                        "resource_type": "Study Notes",
                        "title": "Systems notes",
                        "storage_path": storage_path,
                    },
                )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(added[0].uploader_role, "teacher")
        self.assertTrue(added[0].is_teacher_verified)
        self.assertTrue(added[0].is_verified)
        self.assertFalse(added[0].is_pinned)
        log_user_activity.assert_called_once_with(
            teacher,
            "upload_note",
            "Systems notes",
        )

    def test_student_downloads_are_tracked_separately_from_all_downloads(self):
        self.authenticate()
        student = SimpleNamespace(id=12, role="student")
        note = SimpleNamespace(
            id=91,
            is_verified=True,
            user_id=4,
            file_path="notes/study.pdf",
            content_type="application/pdf",
            original_filename="study.pdf",
            downloads=3,
            student_downloads=2,
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=student),
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module, "download_pdf", return_value=b"%PDF-test"),
                patch.object(app_module.db.session, "commit"),
            ):
                response = self.client.get("/notes/download/91")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(note.downloads, 4)
        self.assertEqual(note.student_downloads, 3)


if __name__ == "__main__":
    unittest.main()
