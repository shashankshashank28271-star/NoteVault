import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module
from services import ai_service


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
            title="Introduction to Electrical Engineering",
            description="Basic electrical engineering concepts",
            is_verified=True,
            user_id=1,
            subject_code="EEE",
            module_number="Electrical Fundamentals",
            branch="EEE",
            semester="Sem 2",
            file_path="notes/test.pdf",
            original_filename="test.pdf",
            file_hash="a" * 64,
        )
        self.record = {
            "file_hash": self.note.file_hash,
            "extracted_text": "Document text",
            "summary_text": None,
            "flashcards_json": None,
            "mind_map_json": None,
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

    def test_summary_endpoint_generates_and_caches_structured_result(self):
        summary = (
            "## Key Concepts\n- Main concept\n\n"
            "## Important Details\n- Supporting detail"
        )
        cached_record = {**self.record, "summary_text": "Outdated plain text"}
        cache_update = Mock()
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=cached_record),
                patch.object(ai_service, "generate_summary", return_value=summary),
                patch.object(app_module, "update_cached_content", new=cache_update),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"summary": summary, "cached": False})
        cache_update.assert_called_once_with(
            self.note.file_hash,
            "summary_text",
            summary,
        )

    def test_summary_endpoint_returns_valid_cached_result(self):
        summary = (
            "## Key Concepts\n- Main concept\n\n"
            "## Important Details\n- Supporting detail"
        )
        cached_record = {**self.record, "summary_text": summary}
        generate = Mock()
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=cached_record),
                patch.object(ai_service, "generate_summary", new=generate),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"summary": summary, "cached": True})
        generate.assert_not_called()

    def test_summary_endpoint_returns_provider_unavailable_error(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(
                    ai_service,
                    "generate_summary",
                    side_effect=ai_service.AIServiceUnavailable("Provider busy."),
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {"error": "Provider busy."})

    def test_scanned_pdf_returns_a_friendly_empty_text_error(self):
        self.note.original_filename = "IEE modle paper"
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=None),
                patch.object(
                    app_module,
                    "extract_document_text",
                    return_value={"extracted_text": ""},
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.get_json(),
            {
                "error": (
                    "This PDF appears to be scanned/image-based and cannot be "
                    "summarized automatically yet."
                )
            },
        )

    def test_empty_docx_keeps_the_existing_extractable_text_error(self):
        self.note.original_filename = "test.docx"
        self.note.file_path = "notes/test.docx"
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=None),
                patch.object(
                    app_module,
                    "extract_document_text",
                    return_value={"extracted_text": ""},
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.get_json(),
            {"error": "This document has no extractable text."},
        )

    def test_summary_endpoint_handles_invalid_provider_output(self):
        response = self.request_with(
            [
                patch.object(app_module, "get_note_record", return_value=self.record),
                patch.object(
                    ai_service,
                    "generate_summary",
                    side_effect=ValueError("Invalid generated structure"),
                ),
            ],
            "/api/notes/42/summary",
        )

        self.assertEqual(response.status_code, 502)
        self.assertIn("Could not create a summary", response.get_json()["error"])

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
                patch.object(app_module, "find_fallback_flashcards", return_value=None),
                patch.object(app_module, "save_fallback_flashcards"),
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
        with patch.object(
            app_module,
            "get_note_record",
            return_value=cached_record,
        ) as cached_record_lookup:
            response = self.request_with(
                [
                    patch.object(ai_service, "generate_flashcards", return_value=[]),
                    patch.object(
                        app_module,
                        "find_fallback_flashcards",
                        return_value=None,
                    ),
                ],
                "/api/notes/42/flashcards",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["flashcards"][0],
            {"question": "Question 0", "answer": "Answer 0"},
        )
        self.assertTrue(response.get_json()["cached"])
        cached_record_lookup.assert_called_once_with(42)

    def test_flashcards_generate_from_metadata_when_note_id_is_missing(self):
        context = {
            "title": "Introduction to Electrical Engineering",
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": "Basic electrical engineering concepts",
            "branch": "EEE",
            "semester": "Sem 2",
        }
        flashcards = [
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]
        with (
            patch.object(app_module, "find_fallback_flashcards", return_value=None),
            patch.object(app_module, "save_fallback_flashcards") as save_cache,
            patch.object(
                ai_service,
                "generate_flashcards_from_metadata",
                return_value=flashcards,
            ) as generate,
        ):
            response = self.request_with(
                [
                    patch.object(app_module.db.session, "get", return_value=None),
                    patch.object(app_module, "get_note_record", return_value=None),
                ],
                "/api/notes/42/flashcards",
                json={"note_context": context},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["flashcards"], flashcards)
        self.assertFalse(response.get_json()["cached"])
        generate.assert_called_once_with(context)
        save_cache.assert_called_once_with(42, 1, flashcards)

    def test_missing_note_uses_user_scoped_fallback_flashcard_cache(self):
        flashcards = [
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]
        with (
            patch.object(app_module, "find_fallback_flashcards", return_value=flashcards)
                as find_cache,
            patch.object(
                ai_service,
                "generate_flashcards_from_metadata",
            ) as generate,
        ):
            response = self.request_with(
                [
                    patch.object(app_module.db.session, "get", return_value=None),
                    patch.object(app_module, "get_note_record", return_value=None),
                ],
                "/api/notes/42/flashcards",
                json={"note_context": {
                    "title": "Introduction to Electrical Engineering",
                }},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["cached"])
        self.assertEqual(response.get_json()["flashcards"], flashcards)
        find_cache.assert_called_once_with(42, 1)
        generate.assert_not_called()

    def test_flashcards_fall_back_to_note_metadata_when_storage_is_unavailable(self):
        flashcards = [
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]
        with (
            patch.object(app_module, "find_fallback_flashcards", return_value=None),
            patch.object(app_module, "save_fallback_flashcards"),
            patch.object(app_module, "update_cached_content") as update_cache,
            patch.object(
                app_module,
                "extract_document_text",
                side_effect=RuntimeError("Storage unavailable"),
            ),
            patch.object(
                ai_service,
                "generate_flashcards_from_metadata",
                return_value=flashcards,
            ) as generate,
        ):
            response = self.request_with(
                [
                    patch.object(
                        app_module,
                        "get_note_record",
                        return_value={**self.record, "extracted_text": ""},
                    ),
                ],
                "/api/notes/42/flashcards",
                json={"note_context": {"subject": "client subject"}},
            )

        self.assertEqual(response.status_code, 200)
        generate.assert_called_once_with({
            "title": "Introduction to Electrical Engineering",
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": "Basic electrical engineering concepts",
            "branch": "EEE",
            "semester": "Sem 2",
        })
        update_cache.assert_called_once_with(
            self.note.file_hash,
            "flashcards_json",
            flashcards,
        )

    def test_flashcards_metadata_fallback_does_not_bypass_note_ownership(self):
        self.note.is_verified = False
        self.note.user_id = 99
        with patch.object(
            ai_service,
            "generate_flashcards_from_metadata",
        ) as generate:
            response = self.request_with(
                [],
                "/api/notes/42/flashcards",
                json={"note_context": {
                    "title": "Introduction to Electrical Engineering",
                }},
            )

        self.assertEqual(response.status_code, 404)
        generate.assert_not_called()

    def test_flashcards_without_note_context_generate_with_fallback_title(self):
        flashcards = [
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]
        with (
            patch.object(app_module, "find_fallback_flashcards", return_value=None),
            patch.object(app_module, "save_fallback_flashcards"),
            patch.object(
                ai_service,
                "generate_flashcards_from_metadata",
                return_value=flashcards,
            ) as generate,
        ):
            response = self.request_with(
                [
                    patch.object(app_module.db.session, "get", return_value=None),
                    patch.object(app_module, "get_note_record", return_value=None),
                ],
                "/api/notes/42/flashcards",
                json={"note_context": {}},
            )

        self.assertEqual(response.status_code, 200)
        generate.assert_called_once_with({
            "title": "Study Note",
            "subject": "",
            "module": "",
            "description": "",
            "branch": "",
            "semester": "",
        })

    def test_mind_map_endpoint_saves_generated_shallow_data(self):
        mind_map = {
            "title": "Wave Motion",
            "branches": [
                {
                    "label": "Properties",
                    "items": [
                        {"label": "Frequency", "items": []},
                        {"label": "Amplitude", "items": []},
                    ],
                },
                {
                    "label": "Equations",
                    "items": [
                        {"label": "Wave speed", "items": []},
                        {"label": "Wavelength", "items": []},
                    ],
                },
            ],
        }
        with patch.object(app_module, "update_cached_content") as update_cache:
            response = self.request_with(
                [
                    patch.object(
                        app_module,
                        "get_note_record",
                        return_value=self.record,
                    ),
                    patch.object(
                        ai_service,
                        "generate_mind_map",
                        return_value=mind_map,
                    ),
                ],
                "/api/notes/42/mind-map",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"mind_map": mind_map, "cached": False},
        )
        update_cache.assert_called_once_with(
            self.note.file_hash,
            "mind_map_json",
            mind_map,
        )

    def test_mind_map_endpoint_returns_a_valid_cached_map_without_generating(self):
        mind_map = {
            "title": "Wave Motion",
            "branches": [
                {"label": "Properties", "items": ["Frequency", "Amplitude"]},
                {"label": "Equations", "items": ["Wave speed", "Wavelength"]},
            ],
        }
        record = {**self.record, "mind_map_json": mind_map}
        with patch.object(ai_service, "generate_mind_map") as generate:
            response = self.request_with(
                [
                    patch.object(
                        app_module,
                        "get_note_record",
                        return_value=record,
                    ),
                ],
                "/api/notes/42/mind-map",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "mind_map": {
                    "title": "Wave Motion",
                    "branches": [
                        {
                            "label": "Properties",
                            "items": [
                                {"label": "Frequency", "items": []},
                                {"label": "Amplitude", "items": []},
                            ],
                        },
                        {
                            "label": "Equations",
                            "items": [
                                {"label": "Wave speed", "items": []},
                                {"label": "Wavelength", "items": []},
                            ],
                        },
                    ],
                },
                "cached": True,
            },
        )
        generate.assert_not_called()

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

    def test_question_endpoint_extracts_document_text_when_cache_is_empty(self):
        context = {
            "title": self.note.title,
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": self.note.description,
        }
        source_text = "Extracted from the stored PDF."
        answer = Mock(return_value="Study answer")
        with (
            patch.object(
                app_module,
                "get_note_record",
                return_value={**self.record, "extracted_text": ""},
            ),
            patch.object(
                app_module,
                "extract_document_text",
                return_value={"extracted_text": source_text},
            ) as extract,
            patch.object(ai_service, "answer_question", new=answer),
        ):
            response = self.request_with(
                [],
                "/api/notes/42/ask",
                json={
                    "question": "What is the key idea?",
                    "history": [],
                    "note_context": context,
                },
            )

        self.assertEqual(response.status_code, 200)
        extract.assert_called_once_with(
            self.note.file_path,
            self.note.original_filename,
            include_file_bytes=True,
        )
        answer.assert_called_once_with(
            source_text,
            "What is the key idea?",
            [],
            metadata={
                "title": self.note.title,
                "subject": self.note.subject_code,
                "module": self.note.module_number,
                "description": self.note.description,
                "branch": self.note.branch,
                "semester": self.note.semester,
            },
        )

    def test_question_endpoint_uses_note_metadata_when_source_cannot_be_loaded(self):
        context = {
            "title": self.note.title,
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": self.note.description,
        }
        answer = Mock(return_value="General study answer")
        with (
            patch.object(
                app_module,
                "get_note_record",
                return_value={**self.record, "extracted_text": ""},
            ),
            patch.object(
                app_module,
                "extract_document_text",
                side_effect=OSError("Storage download failed"),
            ),
            patch.object(
                app_module,
                "download_pdf",
                side_effect=OSError("Storage download failed"),
            ),
            patch.object(ai_service, "answer_question", new=answer),
        ):
            response = self.request_with(
                [],
                "/api/notes/42/ask",
                json={
                    "question": "What is voltage?",
                    "history": [],
                    "note_context": context,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"answer": "General study answer"})
        answer.assert_called_once_with(
            "",
            "What is voltage?",
            [],
            metadata={
                "title": self.note.title,
                "subject": self.note.subject_code,
                "module": self.note.module_number,
                "description": self.note.description,
                "branch": self.note.branch,
                "semester": self.note.semester,
            },
        )

    def test_scanned_pdf_is_sent_to_gemini_when_text_extraction_is_empty(self):
        pdf_bytes = b"%PDF-1.7-scanned-document"
        answer = Mock(return_value="Answer grounded in the PDF.")
        with (
            patch.object(
                app_module,
                "get_note_record",
                return_value={**self.record, "extracted_text": ""},
            ),
            patch.object(
                app_module,
                "extract_document_text",
                return_value={
                    "extracted_text": "",
                    "content_type": "application/pdf",
                    "file_bytes": pdf_bytes,
                },
            ) as extract,
            patch.object(ai_service, "answer_question", new=answer),
            self.assertLogs(app_module.app.logger, level="INFO") as logs,
        ):
            response = self.request_with(
                [],
                "/api/notes/42/ask",
                json={
                    "question": "Explain the diagram.",
                    "history": [{"role": "user", "content": "Previous question"}],
                },
            )

        self.assertEqual(response.status_code, 200)
        extract.assert_called_once_with(
            self.note.file_path,
            self.note.original_filename,
            include_file_bytes=True,
        )
        answer.assert_called_once_with(
            "",
            "Explain the diagram.",
            [{"role": "user", "content": "Previous question"}],
            metadata={
                "title": self.note.title,
                "subject": self.note.subject_code,
                "module": self.note.module_number,
                "description": self.note.description,
                "branch": self.note.branch,
                "semester": self.note.semester,
            },
            pdf_bytes=pdf_bytes,
        )
        self.assertTrue(any(
            "PDF downloaded=True found=True extracted_text_chars=0" in message
            for message in logs.output
        ))

    def test_missing_note_uses_frontend_metadata_for_ask_ai(self):
        context = {
            "title": self.note.title,
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": self.note.description,
            "branch": self.note.branch,
            "semester": self.note.semester,
        }
        answer = Mock(return_value="General study answer")
        with (
            patch.object(ai_service, "answer_question", new=answer),
        ):
            response = self.request_with(
                [patch.object(app_module.db.session, "get", return_value=None)],
                "/api/notes/42/ask",
                json={
                    "question": "What is voltage?",
                    "history": [],
                    "note_context": context,
                },
            )

        self.assertEqual(response.status_code, 200)
        answer.assert_called_once_with(
            "",
            "What is voltage?",
            [],
            metadata=context,
        )

    def test_ask_ai_without_note_or_metadata_still_calls_answer_service(self):
        answer = Mock(return_value="A general study answer.")
        with patch.object(ai_service, "answer_question", new=answer):
            response = self.request_with(
                [patch.object(app_module.db.session, "get", return_value=None)],
                "/api/notes/42/ask",
                json={
                    "question": "What is voltage?",
                    "history": [{"role": "user", "content": "Previous question"}],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"answer": "A general study answer."})
        answer.assert_called_once_with(
            "",
            "What is voltage?",
            [{"role": "user", "content": "Previous question"}],
            metadata={
                "title": "Study Note",
                "subject": "",
                "module": "",
                "description": "",
                "branch": "",
                "semester": "",
            },
        )
