import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class OnboardingUiTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "full_name": "Ada Student",
                }
            )

    def test_onboarding_page_keeps_profile_fields_and_adds_dynamic_progress(self):
        with (
            patch.object(app_module, "get_user_profile", return_value=None),
            patch.object(app_module, "pending_auth_session_id", return_value="auth-session"),
        ):
            response = self.client.get("/onboarding")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Let's Complete Your Profile", html)
        self.assertIn(
            "Just a few details to personalise your NoteVault academic experience.",
            html,
        )
        self.assertIn("theme.css?v=56", html)
        self.assertIn('action="/onboarding"', html)
        for field in ("user_id", "email", "onboarding_session_token", "full_name",
                      "branch", "semester", "section"):
            self.assertIn(f'name="{field}"', html)
        self.assertIn('data-profile-progress', html)
        self.assertIn('data-profile-required', html)
        self.assertIn('data-profile-role-choice="student"', html)
        self.assertIn('data-profile-role-choice="teacher"', html)
        self.assertIn("onboarding.js", html)
        self.assertIn("Save My Profile", html)

    def test_onboarding_defaults_to_saved_teacher_role(self):
        with (
            patch.object(app_module, "get_user_profile", return_value={
                "role": "teacher",
                "semester": None,
            }),
            patch.object(app_module, "pending_auth_session_id", return_value="auth-session"),
        ):
            response = self.client.get("/onboarding")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('name="role" value="teacher"', html)
        self.assertIn('data-profile-role-choice="teacher"\n                                aria-pressed="true"', html)

    def test_invalid_submission_shows_existing_validation_and_does_not_save(self):
        with (
            patch.object(app_module, "restore_onboarding_session", return_value={
                "user_id": "supabase-user",
                "email": "student@example.com",
                "auth_session_id": "auth-session",
            }),
            patch.object(app_module, "get_user_profile", return_value=None),
            patch.object(app_module, "save_user_profile") as save_profile,
        ):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "onboarding_session_token": "test-token",
                    "full_name": "",
                    "branch": app_module.BRANCHES_DATA[0]["code"],
                    "semester": "3",
                    "section": app_module.SECTION_OPTIONS[0],
                },
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Complete each field with a valid profile option.", response.data)
        save_profile.assert_not_called()

    def test_valid_submission_saves_profile_and_redirects_to_dashboard(self):
        branch = app_module.BRANCHES_DATA[0]["code"]
        section = app_module.SECTION_OPTIONS[0]
        user = SimpleNamespace(
            id=12,
            full_name="Ada Student",
            branch_code=branch,
            role="student",
            academic_year="2026-2027",
        )

        with (
            patch.object(app_module, "restore_onboarding_session", return_value={
                "user_id": "supabase-user",
                "email": "student@example.com",
                "auth_session_id": "auth-session",
            }),
            patch.object(app_module, "get_user_profile", return_value=None),
            patch.object(app_module, "save_user_profile") as save_profile,
            patch.object(app_module, "update_auth_user_metadata"),
            patch.object(app_module, "_local_user_from_profile", return_value=user),
            patch.object(app_module, "delete_auth_session"),
            patch.object(
                app_module,
                "set_auth_session",
                side_effect=lambda response, *args, **kwargs: response,
            ),
        ):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "onboarding_session_token": "test-token",
                    "full_name": "Ada Student",
                    "branch": branch,
                    "semester": "3",
                    "section": section,
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        saved_profile = save_profile.call_args.args[0]
        self.assertEqual(saved_profile["full_name"], "Ada Student")
        self.assertEqual(saved_profile["branch"], branch)
        self.assertEqual(saved_profile["semester"], 3)
        self.assertEqual(saved_profile["section"], section)
        self.assertEqual(saved_profile["role"], "student")
        self.assertTrue(saved_profile["onboarding_completed"])

    def test_teacher_submission_saves_selected_role_and_optional_designation(self):
        user = SimpleNamespace(
            id=13,
            full_name="Ada Faculty",
            branch_code=None,
            role="student",
            academic_year="2026-2027",
            designation="Professor",
            teacher_status="pending",
        )

        with (
            patch.object(app_module, "restore_onboarding_session", return_value={
                "user_id": "supabase-user",
                "email": "student@example.com",
                "auth_session_id": "auth-session",
            }),
            patch.object(app_module, "get_user_profile", return_value=None),
            patch.object(app_module, "save_user_profile") as save_profile,
            patch.object(app_module, "update_auth_user_metadata"),
            patch.object(app_module, "_local_user_from_profile", return_value=user),
            patch.object(app_module, "delete_auth_session"),
            patch.object(
                app_module,
                "set_auth_session",
                side_effect=lambda response, *args, **kwargs: response,
            ) as auth_session,
        ):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "onboarding_session_token": "test-token",
                    "role": "teacher",
                    "full_name": "Ada Faculty",
                    "designation": "Professor",
                },
            )

        self.assertEqual(response.status_code, 302)
        saved_profile = save_profile.call_args.args[0]
        self.assertEqual(saved_profile["role"], "teacher")
        self.assertEqual(saved_profile["teacher_status"], "pending")
        self.assertEqual(saved_profile["designation"], "Professor")
        self.assertEqual(saved_profile["semester"], 1)
        self.assertEqual(saved_profile["section"], "")
        save_profile.assert_called_once()
        self.assertFalse(save_profile.call_args.kwargs["teacher_approved"])
        self.assertEqual(auth_session.call_args.kwargs["role"], "student")
        self.assertEqual(auth_session.call_args.kwargs["designation"], "Professor")

    def test_faculty_invite_code_cannot_bypass_admin_approval(self):
        with self.client.session_transaction() as browser_session:
            browser_session["email"] = "teacher@example.com"
        user = SimpleNamespace(
            id=13,
            full_name="Ada Faculty",
            branch_code="CSE",
            role="student",
            academic_year="2026-2027",
            designation="Professor",
            teacher_status="pending",
        )
        with (
            patch.object(app_module, "restore_onboarding_session", return_value={
                "user_id": "supabase-user",
                "email": "teacher@example.com",
                "auth_session_id": "auth-session",
            }),
            patch.object(app_module, "get_user_profile", return_value=None),
            patch.object(app_module, "save_user_profile") as save_profile,
            patch.object(app_module, "update_auth_user_metadata"),
            patch.object(app_module, "_local_user_from_profile", return_value=user),
            patch.object(app_module, "delete_auth_session"),
            patch.object(
                app_module,
                "set_auth_session",
                side_effect=lambda response, *args, **kwargs: response,
            ) as auth_session,
        ):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": "supabase-user",
                    "email": "teacher@example.com",
                    "onboarding_session_token": "test-token",
                    "role": "teacher",
                    "full_name": "Ada Faculty",
                    "branch": "CSE",
                    "faculty_invite_code": "UNTRUSTED-SUBMITTED-VALUE",
                },
            )

        self.assertEqual(response.status_code, 302, response.get_data(as_text=True))
        self.assertFalse(save_profile.call_args.kwargs["teacher_approved"])
        self.assertEqual(auth_session.call_args.kwargs["role"], "student")
        self.assertEqual(auth_session.call_args.kwargs["teacher_status"], "pending")
