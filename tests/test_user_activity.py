import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


USER_ID = "123e4567-e89b-12d3-a456-426614174000"


class UserActivityTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.admin = SimpleNamespace(
            auth_user_id=USER_ID,
            full_name="NoteVault Owner",
            email=app_module.ACTIVITY_ADMIN_EMAIL,
            role="teacher",
        )
        with self.client.session_transaction() as browser_session:
            browser_session.update({
                "user_id": USER_ID,
                "email": app_module.ACTIVITY_ADMIN_EMAIL,
                "full_name": "NoteVault Owner",
                "role": "teacher",
                "logged_in": True,
            })

    def test_activity_helper_inserts_normalized_user_identity(self):
        client = Mock()
        user = SimpleNamespace(
            auth_user_id=USER_ID,
            email="  Student@Example.com ",
            full_name=" Test Student ",
            role="teacher",
        )

        with app_module.app.app_context():
            with patch.object(app_module, "supabase_admin_client", return_value=client):
                app_module.log_user_activity(user, "UPLOAD_NOTE", "  Lecture 1  ")

        client.table.assert_called_once_with("user_activity")
        client.table.return_value.insert.assert_called_once_with({
            "user_id": USER_ID,
            "user_email": "student@example.com",
            "user_name": "Test Student",
            "role": "teacher",
            "action": "upload_note",
            "details": "Lecture 1",
        })

    def test_activity_helper_does_not_raise_when_supabase_is_unavailable(self):
        user = SimpleNamespace(
            auth_user_id=USER_ID,
            email="student@example.com",
            full_name="Test Student",
            role="student",
        )
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "supabase_admin_client",
                    side_effect=RuntimeError("Supabase unavailable"),
                ),
                patch.object(app_module.app.logger, "exception") as log_exception,
            ):
                app_module.log_user_activity(user, "login")

        log_exception.assert_called_once()

    def test_admin_activity_page_shows_users_and_activity_counts(self):
        profile = {
            "user_id": USER_ID,
            "full_name": "Test Teacher",
            "email": "teacher@example.com",
            "role": "teacher",
        }
        activities = [
            {"user_id": USER_ID, "created_at": "2026-12-20T14:00:00+00:00"},
            {"user_id": USER_ID, "created_at": "2026-12-20T13:00:00+00:00"},
        ]
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.admin),
                patch.object(app_module, "verify_active_device_session", return_value=True),
                patch.object(
                    app_module,
                    "_fetch_supabase_rows",
                    side_effect=[[profile], activities],
                ),
            ):
                response = self.client.get("/admin/activity")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(f"/admin/activity/{USER_ID}", html)
        self.assertIn("Test Teacher", html)
        self.assertIn("teacher@example.com", html)
        self.assertIn("Teacher", html)
        self.assertIn("2026-12-20T14:00:00+00:00", html)
        self.assertIn(">2</span>", html)

    def test_admin_activity_detail_shows_newest_first_timeline(self):
        profile = {
            "user_id": USER_ID,
            "full_name": "Test Teacher",
            "email": "teacher@example.com",
            "role": "teacher",
        }
        activities = [
            {
                "user_id": USER_ID,
                "role": "teacher",
                "action": "community_post",
                "details": "Shared class notes",
                "created_at": "2026-12-20T14:00:00+00:00",
            },
            {
                "user_id": USER_ID,
                "role": "student",
                "action": "login",
                "details": "Authenticated sign-in",
                "created_at": "2026-12-20T13:00:00+00:00",
            },
        ]
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.admin),
                patch.object(app_module, "verify_active_device_session", return_value=True),
                patch.object(
                    app_module,
                    "_fetch_supabase_rows",
                    side_effect=[[profile], activities],
                ),
            ):
                response = self.client.get(f"/admin/activity/{USER_ID}")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Community Post", html)
        self.assertIn("Shared class notes", html)
        self.assertIn("Authenticated sign-in", html)
        self.assertLess(html.index("Shared class notes"), html.index("Authenticated sign-in"))

    def test_non_admin_cannot_read_activity_pages(self):
        user = SimpleNamespace(email="student@example.com")
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "verify_active_device_session", return_value=True),
                patch.object(app_module, "_fetch_supabase_rows") as fetch_rows,
            ):
                response = self.client.get("/admin/activity")

        self.assertEqual(response.status_code, 403)
        fetch_rows.assert_not_called()


if __name__ == "__main__":
    unittest.main()
