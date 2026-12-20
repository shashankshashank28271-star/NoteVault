import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class RequestsUiTests(unittest.TestCase):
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
                    "semester": 1,
                    "logged_in": True,
                }
            )
        self.user = SimpleNamespace(
            id=42,
            auth_user_id="supabase-user",
            full_name="Ada Student",
            email="student@example.com",
            branch_code="CE",
            semester=1,
        )
        self.subject_catalog = {
            "CV": {
                "Sem 1": [
                    {
                        "code": "CS101",
                        "name": "Systems",
                        "modules": [{"number": 1, "title": "Foundations"}],
                    }
                ]
            }
        }

    def test_requests_page_renders_existing_cards_and_working_filters(self):
        open_request = SimpleNamespace(
            id=7,
            title="Study notes - CS101 - Module 1",
            description="Looking for a clear module summary.",
            subject_code="CS101",
            module_number="Module 1",
            branch="CV",
            semester="Sem 1",
            requester=SimpleNamespace(full_name="Ada Student"),
            created_at=datetime(2026, 12, 1),
            fulfilled_note=None,
        )
        query = Mock()
        query.filter_by.return_value.order_by.return_value.limit.return_value.all.side_effect = [
            [open_request],
            [],
        ]
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(
                    app_module,
                    "curriculum_subject_catalog",
                    return_value=self.subject_catalog,
                ),
                patch.object(app_module.NoteRequest, "query", query),
            ):
                response = self.client.get("/requests")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Looking for", html)
        self.assertIn(">Notes?</span>", html)
        self.assertIn("Request the study materials you need", html)
        self.assertIn('name="branch"', html)
        self.assertIn('name="semester"', html)
        self.assertIn('name="subject_code"', html)
        self.assertIn('name="module_number"', html)
        self.assertIn('name="resource_type"', html)
        self.assertIn('name="description"', html)
        self.assertIn("Ada Student", html)
        self.assertIn("CS101", html)
        self.assertIn("Module 1", html)
        self.assertIn("data-request-card", html)
        self.assertNotIn("data-request-search", html)
        self.assertNotIn('type="search"', html)
        self.assertIn("data-request-status-filter", html)
        self.assertIn("requests.js", html)
        self.assertIn("request_id=7", html)

    def test_request_submission_keeps_existing_validation_and_database_write(self):
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(
                    app_module,
                    "curriculum_subject_catalog",
                    return_value=self.subject_catalog,
                ),
                patch.object(app_module, "NoteRequest") as request_model,
                patch.object(app_module, "create_shared_note_request") as shared_create,
                patch.object(app_module.db.session, "add") as add,
                patch.object(app_module.db.session, "flush"),
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/requests",
                    data={
                        "branch": "CV",
                        "semester": "Sem 1",
                        "subject_code": "CS101",
                        "module_number": "Module 1",
                        "resource_type": app_module.REQUEST_RESOURCE_TYPES[0],
                        "description": "Please include worked examples.",
                    },
                )

        self.assertEqual(response.status_code, 302)
        request_model.assert_called_once_with(
            user_id=42,
            subject_code="CS101",
            module_number="Module 1",
            branch="CV",
            semester="Sem 1",
            title="Complete Module Notes - CS101 - Module 1",
            description="Please include worked examples.",
        )
        add.assert_called_once_with(request_model.return_value)
        commit.assert_called_once()
        shared_create.assert_called_once()
