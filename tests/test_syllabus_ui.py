import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class SyllabusUiTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "local_user_id": 42,
                    "full_name": "Ada Student",
                    "branch": "CV",
                    "semester": 5,
                    "section": "A",
                    "logged_in": True,
                }
            )
        self.subject_catalog = {
            "CV": {
                "Sem 5": [
                    {
                        "code": "CS101",
                        "name": "Systems",
                        "modules": [
                            {"number": 1, "title": "Foundations"},
                            {"number": 2, "title": "Applications"},
                        ],
                    }
                ]
            }
        }

    def test_syllabus_overview_uses_real_catalog_totals(self):
        with (
            patch.object(app_module, "get_current_user", return_value=None),
            patch.object(
                app_module,
                "curriculum_subject_catalog",
                return_value=self.subject_catalog,
            ),
        ):
            with self.client.session_transaction() as browser_session:
                browser_session.clear()
            response = self.client.get("/syllabus")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Explore Your", html)
        self.assertIn(">Academic Journey</span>", html)
        self.assertIn('data-syllabus-counter="8">0</span>', html)
        self.assertIn('data-syllabus-counter="1">0</span>', html)
        self.assertNotIn("Total Modules", html)
        self.assertNotIn("Completed Modules", html)
        self.assertNotIn("Academic progress", html)
        self.assertNotIn("YOUR LEARNING PATH", html)
        self.assertNotIn("data-progress-", html)
        self.assertIn("Choose a department and semester", html)
        self.assertIn("01 / 03", html)
        self.assertIn('data-curriculum-branch', html)
        self.assertIn('data-curriculum-semester', html)
        self.assertIn('data-curriculum-subject', html)
        self.assertIn("syllabus.js", html)

    def test_selected_subject_renders_existing_modules_and_saved_progress(self):
        modules = [
            SimpleNamespace(
                module_number=1,
                title="Foundations",
                description="Existing module outline, line one.\nLine two.",
            ),
            SimpleNamespace(
                module_number=2,
                title="Applications",
                description="Existing applications outline.",
            ),
        ]
        subject = SimpleNamespace(
            id=12,
            code="CS101-CE",
            branch_code="CE",
            name="Systems",
            cycle="Common",
            credits=3,
            modules=SimpleNamespace(all=Mock(return_value=modules)),
            syllabus_detail=SimpleNamespace(
                cie_pattern="Existing CIE pattern",
                see_pattern="Existing SEE pattern",
                textbooks="Existing textbook",
                reference_books="Existing reference",
            ),
        )
        subject_query = Mock()
        subject_query.filter_by.return_value.order_by.return_value.all.return_value = [subject]
        progress_query = Mock()
        progress_query.filter_by.return_value.all.return_value = [
            SimpleNamespace(
                subject_code="CS101-CE",
                module_number="Module 1",
                completed=True,
            )
        ]
        user = SimpleNamespace(id=42)

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(
                    app_module,
                    "curriculum_subject_catalog",
                    return_value=self.subject_catalog,
                ),
                patch.object(app_module.Subject, "query", subject_query),
                patch.object(app_module.SyllabusProgress, "query", progress_query),
            ):
                response = self.client.get(
                    "/syllabus?branch=CV&semester=5&subject_code=CS101"
                )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Systems", html)
        self.assertIn("CS101", html)
        self.assertIn("3 Credits", html)
        self.assertIn("Sem 5", html)
        self.assertIn("2 modules", html)
        self.assertIn("Existing module outline, line one.\nLine two.", html)
        self.assertIn("Existing CIE pattern", html)
        self.assertIn("Existing SEE pattern", html)
        self.assertIn("Existing textbook", html)
        self.assertNotIn("Academic progress", html)
        self.assertNotIn("data-progress-", html)
        self.assertIn('data-module-number="Module 1"', html)
        self.assertIn('data-module-accordion', html)
        self.assertIn('href="/find-notes?', html)
        self.assertIn('checked>', html)
        self.assertIn("Completed", html)

    def test_module_completion_endpoint_saves_existing_progress_record(self):
        subject = SimpleNamespace(id=12, code="CS101-CE")
        module = SimpleNamespace(id=21)
        progress = SimpleNamespace(completed=False)
        subject_query = Mock()
        subject_query.filter_by.return_value.first.return_value = subject
        module_query = Mock()
        module_query.filter_by.return_value.first.return_value = module
        progress_query = Mock()
        progress_query.filter_by.return_value.first.return_value = progress
        user = SimpleNamespace(id=42)

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module.Subject, "query", subject_query),
                patch.object(app_module.Module, "query", module_query),
                patch.object(app_module.SyllabusProgress, "query", progress_query),
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/syllabus/toggle",
                    json={
                        "subject_code": "CS101-CE",
                        "module_number": "Module 1",
                        "completed": True,
                    },
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True, "completed": True})
        self.assertTrue(progress.completed)
        commit.assert_called_once()
