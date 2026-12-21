import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import app as app_module
from flask import render_template


class DashboardRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "yashas.70195@gmail.com",
                    "local_user_id": 42,
                    "full_name": "Ada Lovelace",
                    "branch": "CV",
                    "semester": 5,
                    "section": "A",
                    "logged_in": True,
                }
            )

    def test_contributor_data_removes_email_before_template_rendering(self):
        with app_module.app.app_context():
            with patch.object(app_module, "get_top_contributors", return_value=[{
                "name": "Student",
                "email": "private@example.edu",
                "user_id": "profile-1",
                "branch": "CSE",
            }]):
                contributors, error = app_module.contributor_data()

        self.assertIsNone(error)
        self.assertEqual(len(contributors), 1)
        self.assertNotIn("email", contributors[0])
        self.assertEqual(contributors[0]["user_id"], "profile-1")

    def test_student_verification_actions_are_hidden_form_fields(self):
        user = SimpleNamespace(
            id=8,
            role="teacher",
            full_name="Test Teacher",
            branch_code="CSE",
        )
        for is_verified, action, label in (
            (False, "verify", "Verify Student"),
            (True, "revoke", "Revoke"),
        ):
            student = {
                "user_id": "student-id",
                "full_name": "Test Student",
                "branch": "CSE",
                "semester_label": "Sem 1",
                "section_label": "Sec A",
                "is_verified": is_verified,
            }
            with self.subTest(action=action), app_module.app.test_request_context(
                "/dashboard"
            ):
                html = render_template(
                    "dashboard.html",
                    user=user,
                    current_user=user,
                    user_role="teacher",
                    teacher_students=[student],
                    student_filter_branch="all",
                    student_filter_semester="all",
                    student_filter_section="all",
                    branches=[],
                )

            self.assertIn(
                f'<input type="hidden" name="action" value="{action}">',
                html,
            )
            self.assertIn(label, html)
            self.assertNotIn('button type="submit" name="action"', html)

    def test_dashboard_stats_use_active_supabase_contributor_catalog(self):
        verified_query = Mock()
        verified_query.options.return_value = verified_query
        verified_query.order_by.return_value = verified_query
        verified_query.limit.return_value = verified_query
        verified_query.all.return_value = [
            SimpleNamespace(
                id=88,
                title="Signal Processing",
                uploader_role="student",
                uploader=SimpleNamespace(full_name="Morgan Lee"),
                user_id=73,
                semester="Sem 1",
                branch="CV",
                resource_type="Study Notes",
                subject_code="B25MCS101",
                module_number="Module 2",
                page_count=12,
            )
        ]
        verified_query.filter.return_value = verified_query

        uploads_query = Mock()
        uploads_query.options.return_value = uploads_query
        uploads_query.order_by.return_value = uploads_query
        uploads_query.limit.return_value = uploads_query
        uploads_query.all.return_value = []

        note_query = Mock()
        note_query.count.return_value = 17
        ai_ready_query = Mock()
        ai_ready_query.count.return_value = 8
        note_query.filter.return_value = ai_ready_query
        note_query.filter_by.side_effect = lambda **filters: (
            verified_query if filters == {"is_verified": True} else uploads_query
        )
        user = SimpleNamespace(
            id=42,
            auth_user_id="auth-42",
            full_name="Yashas",
            email="yashas.70195@gmail.com",
            branch_code="CV",
            semester=5,
            section="A",
            role="student",
            gender="girl",
        )

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={
                    88: {
                        "average_rating": 4.5,
                        "rating_count": 2,
                        "user_rating": 0,
                    },
                }),
                patch.object(
                    app_module,
                    "get_user_profile",
                    return_value={"avatar_url": "https://example.test/yashas.png"},
                ),
                patch.object(app_module, "contributor_data", return_value=(
                    [{
                        "name": "Yashas",
                        "user_id": "profile-yashas",
                        "upload_count": 2,
                        "note_ids": [420, 421],
                        "branch": "CSE",
                        "semester": 1,
                        "section": "A",
                        "avatar_url": "https://example.test/yashas.png",
                    }],
                    None,
                )),
                patch.object(
                    app_module,
                    "get_notes_for_uploader",
                    return_value={
                        "name": "Yashas",
                        "note_ids": [420, 421],
                    },
                ) as uploader_notes,
                patch.object(app_module, "count_active_notes", return_value=2) as active_note_count,
                patch.object(app_module, "get_contributor_rating_summaries", return_value={
                    "profile-yashas": {
                        "average_rating": 4.8,
                        "rating_count": 12,
                    },
                }),
                patch.object(app_module, "list_open_note_requests", return_value=[{
                    "id": 13,
                    "local_request_id": None,
                    "requester_name": "A Student",
                    "subject_code": "B25CS101",
                    "module_number": "Module 2",
                    "branch": "CV",
                    "semester": "Sem 5",
                }]),
                patch.object(app_module.Note, "query", note_query),
            ):
                response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("STUDENT DASHBOARD", html)
        self.assertNotIn("FACULTY DASHBOARD", html)
        self.assertNotIn("teacher-announcement-panel", html)
        self.assertNotIn("Verified Student Notes", html)
        self.assertIn("Hello, <span class=\"dashboard-welcome-name\">Yashas</span>!", html)
        self.assertIn("yashas.70195@gmail.com", html)
        self.assertIn("CV", html)
        self.assertIn("NoteVault lightning-helmet emblem", html)
        self.assertNotIn("data-gender=", html)
        self.assertNotIn('data-mascot-figure=', html)
        self.assertIn("Semester</small><strong>5</strong>", html)
        self.assertIn("Section</small><strong>A</strong>", html)
        self.assertIn("https://example.test/yashas.png", html)
        leaderboard_html = html.split('<ol class="top-contributors-list">', 1)[1].split(
            "</ol>", 1
        )[0]
        self.assertNotIn("yashas.70195@gmail.com", leaderboard_html)
        self.assertIn("CSE · Sem 1 · Sec A", leaderboard_html)
        self.assertIn("uploader_id=profile-yashas", leaderboard_html)
        self.assertIn('data-dashboard-counter="2"', html)
        self.assertIn('data-dashboard-counter="17"', html)
        self.assertIn('data-dashboard-counter="8"', html)
        self.assertRegex(
            html,
            r'data-dashboard-counter="2"[^>]*>\s*2</span>\s*<strong>My Uploads</strong>',
        )
        self.assertRegex(
            html,
            r'data-dashboard-counter="2"[^>]*>\s*2</span>\s*<strong>Available Notes</strong>',
        )
        uploader_notes.assert_called_once_with("yashas.70195@gmail.com")
        active_note_count.assert_called_once_with()
        self.assertIn("Total Uploads", html)
        self.assertIn("AI-Ready Notes", html)
        self.assertNotIn("Syllabus Modules", html)
        self.assertNotIn("Completed Modules", html)
        self.assertNotIn("Syllabus progress", html)
        self.assertIn("Recently Shared / Quick AI Study", html)
        self.assertIn(
            'class="dashboard-overview-grid dashboard-bento-row dashboard-quick-study-row"',
            html,
        )
        self.assertIn("Requested Notes", html)
        self.assertIn("A Student", html)
        self.assertIn("Fulfill / Upload", html)
        self.assertIn('/upload?shared_request_id=13', html)
        self.assertIn("dashboard-recent-notes-scroll", html)
        self.assertIn("Signal Processing", html)
        self.assertIn("Uploaded by: <strong>Morgan Lee</strong>", html)
        self.assertIn("Sem 1", html)
        self.assertIn("B25MCS101", html)
        self.assertIn("Student Note", html)
        self.assertIn('class="note-card-separator"', html)
        self.assertIn('data-ai-action="summary"', html)
        self.assertIn('data-ai-action="flashcards"', html)
        self.assertIn('data-ai-action="ask"', html)
        self.assertIn('data-ai-action="mind-map"', html)
        self.assertIn("Yashas", html)
        self.assertIn("2 Notes Uploaded", html)
        self.assertIn("4.8 ★", html)
        self.assertIn("(12)", html)
        self.assertIn("View Notes", html)
        self.assertIn("/notes?uploader_id=profile-yashas", html)
        for href in (
            'href="/upload"',
            'href="#dashboard-overview"',
            'href="/find-notes"',
            'href="/syllabus"',
            'href="/profile"',
            'href="/requests"',
            'href="/settings"',
        ):
            self.assertIn(href, html)
        navbar = html.split('<nav class="navbar">', 1)[1].split("</nav>", 1)[0]
        drawer = html.split('<aside id="mobileMenuDrawer"', 1)[1].split("</aside>", 1)[0]
        self.assertNotIn('href="/logout"', navbar)
        self.assertIn('class="mobile-menu-logout" href="/logout">Logout', drawer)
        self.assertIn(
            'href="mailto:shashankshashank28271@gmail.com?subject=NoteVault%20Support%20Request"',
            drawer,
        )
        self.assertIn("Contact Support", drawer)
        self.assertIn("shashankshashank28271@gmail.com", drawer)
        self.assertLess(
            drawer.index('class="mobile-menu-logout"'),
            drawer.index('class="mobile-menu-support-wrap"'),
        )
        self.assertIn('id="avatarChangeButton"', html)
        self.assertIn('id="avatarFileInput"', html)
        self.assertIn('data-avatar-action="edit"', html)
        self.assertIn("Edit / Resize Current Photo", html)
        self.assertIn("Upload New Photo", html)
        self.assertIn('id="avatarCropModal"', html)
        self.assertIn('id="avatarCropRotate"', html)
        self.assertIn('id="avatarCropChangePhoto"', html)
        self.assertIn("profile_avatar.js?v=avatar-crop-v5", html)
        verified_query.limit.assert_not_called()
        verified_query.filter.assert_called_once()
        note_query.filter_by.assert_has_calls(
            [call(is_verified=True), call(user_id=42)]
        )
