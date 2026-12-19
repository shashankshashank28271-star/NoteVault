import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module
from services import ai_service, note_repository


class AIRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "local_user_id": 1,
                    "full_name": "Test Student",
                    "logged_in": True,
                }
            )
        self.user = SimpleNamespace(id=1)
        self.note = SimpleNamespace(
            id=42,
            is_verified=True,
            user_id=1,
            file_path="notes/test.pdf",
            original_filename="test.pdf",
            file_hash="a" * 64,
        )
        self.record = {
            "file_hash": self.note.file_hash,
            "extracted_text": "Document text",
            "summary_text": None,
            "flashcards_json": None,
        }

    def request_with(self, patches, url, json=None):
        with app_module.app.app_context():
            with ExitStack() as stack:
                stack.enter_context(
                    patch.object(
                        app_module,
                        "get_current_user",
                        return_value=self.user,
                    )
                )
                stack.enter_context(
                    patch.object(
                        app_module.db.session,
                        "get",
                        return_value=self.note,
                    )
                )
                for active_patch in patches:
                    stack.enter_context(active_patch)
                return self.client.post(url, json=json)

    def test_summary_returns_generated_content_when_cache_write_fails(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(ai_service, "generate_summary", return_value="Summary"),
                patch.object(
                    note_repository,
                    "_client",
                    side_effect=RuntimeError("cache unavailable"),
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"summary": "Summary", "cached": False},
        )

    def test_legacy_unstructured_summary_cache_is_regenerated(self):
        cached_record = {
            **self.record,
            "summary_text": "This note explains signal processing.",
        }
        response = self.request_with(
            [
                patch.object(
                    app_module,
                    "get_note_record",
                    return_value=cached_record,
                ),
                patch.object(
                    ai_service,
                    "generate_summary",
                    return_value=(
                        "Key Concepts\n- Sampling\n\n"
                        "Important Details\n- Nyquist frequency"
                    ),
                ),
                patch.object(app_module, "update_cached_content"),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["cached"])
        self.assertIn("Key Concepts", response.get_json()["summary"])

    def test_summary_recovers_from_cache_read_failure_using_source_file(self):
        with patch.object(
            app_module,
            "extract_document_text",
            return_value={
                "file_hash": self.note.file_hash,
                "extracted_text": "Recovered document text",
            },
        ) as extract:
            response = self.request_with(
                [
                    patch.object(
                        app_module,
                        "get_note_record",
                        side_effect=RuntimeError("cache unavailable"),
                    ),
                    patch.object(ai_service, "generate_summary", return_value="Summary"),
                    patch.object(
                        note_repository,
                        "_client",
                        side_effect=RuntimeError("cache unavailable"),
                    ),
                ],
                "/api/notes/42/summary",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["summary"], "Summary")
        extract.assert_called_once_with("notes/test.pdf", "test.pdf")

    def test_malformed_cached_flashcards_are_regenerated(self):
        cached_record = {
            **self.record,
            "flashcards_json": "{not valid json",
        }
        flashcards = [
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]
        response = self.request_with(
            [
                patch.object(
                    app_module,
                    "get_note_record",
                    return_value=cached_record,
                ),
                patch.object(ai_service, "generate_flashcards", return_value=flashcards),
                patch.object(app_module, "update_cached_content"),
            ],
            "/api/notes/42/flashcards",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["flashcards"], flashcards)
        self.assertFalse(response.get_json()["cached"])

    def test_legacy_cached_flashcards_are_returned_in_current_shape(self):
        cached_record = {
            **self.record,
            "flashcards_json": [
                {"front": f"Question {index}", "back": f"Answer {index}"}
                for index in range(8)
            ],
        }
        response = self.request_with(
            [
                patch.object(
                    app_module,
                    "get_note_record",
                    return_value=cached_record,
                ),
                patch.object(ai_service, "generate_flashcards", return_value=[]),
            ],
            "/api/notes/42/flashcards",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["flashcards"][0],
            {"question": "Question 0", "answer": "Answer 0"},
        )
        self.assertTrue(response.get_json()["cached"])

    def test_mind_map_endpoint_returns_validated_hierarchical_data(self):
        mind_map = {
            "title": "Wave Motion",
            "branches": [
                {
                    "label": "Properties",
                    "items": [{"label": "Frequency", "items": ["Measured in hertz"]}],
                },
                {
                    "label": "Equations",
                    "items": [{"label": "Wave speed", "items": ["v = fλ"]}],
                },
            ],
        }
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(ai_service, "generate_mind_map", return_value=mind_map),
            ],
            "/api/notes/42/mind-map",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"mind_map": mind_map})

    def test_mind_map_provider_validation_error_is_a_friendly_response(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(
                    ai_service,
                    "generate_mind_map",
                    side_effect=ValueError("Invalid generated structure"),
                ),
            ],
            "/api/notes/42/mind-map",
        )

        self.assertEqual(response.status_code, 502)
        self.assertIn("Could not create a mind map", response.get_json()["error"])

    def test_unavailable_ai_provider_returns_friendly_service_error(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(
                    ai_service,
                    "generate_summary",
                    side_effect=ai_service.AIServiceUnavailable(
                        "AI study tools are not configured."
                    ),
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json(),
            {"error": "AI study tools are not configured."},
        )

    def test_question_endpoint_returns_answer_json(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(ai_service, "answer_question", return_value="Study answer"),
            ],
            "/api/notes/42/ask",
            json={"question": "What is the key idea?", "history": []},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"answer": "Study answer"})
