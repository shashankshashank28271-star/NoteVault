import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from werkzeug.exceptions import RequestEntityTooLarge

import app as app_module


class UploadUiTests(unittest.TestCase):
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
                        "modules": [{"number": 1, "title": "Introduction"}],
                    }
                ]
            }
        }

    def test_upload_page_preserves_metadata_fields_and_file_restrictions(self):
        user = SimpleNamespace(id=42, full_name="Ada Student", role="student")
        with (
            patch.object(app_module, "get_current_user", return_value=user),
            patch.object(
                app_module, "curriculum_subject_catalog", return_value=self.subject_catalog
            ),
        ):
            response = self.client.get("/upload")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Share Your", html)
        self.assertIn(">Knowledge</span>", html)
        self.assertIn("Drag &amp; Drop Your Files Here", html)
        self.assertIn("Upload My Notes", html)
        self.assertIn("theme.css?v=56", html)
        self.assertIn("upload-size-v3", html)
        for field in (
            "branch",
            "semester",
            "subject_code",
            "module_number",
            "resource_type",
            "exam_year",
            "title",
            "description",
            "file",
        ):
            self.assertIn(f'name="{field}"', html)
        self.assertIn('accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"', html)
        self.assertIn("Maximum 25 MB", html)
        self.assertIn("Up to 25 MB", html)
        self.assertIn(
            "<strong>⚠ Note:</strong> Maximum file size is 25 MB.",
            html,
        )
        self.assertIn("If any file is larger than 25 MB,", html)
        self.assertIn("please compress it and upload.", html)
        self.assertIn('data-curriculum-subject-selects', html)
        self.assertIn('id="uploadSuccessState"', html)

    def test_signed_upload_url_rejects_files_over_25_mb(self):
        user = SimpleNamespace(id=42, full_name="Ada Student", role="student")
        with app_module.app.app_context():
            with patch.object(app_module, "get_current_user", return_value=user):
                response = self.client.post(
                    "/api/upload-url",
                    json={
                        "file_name": "large.pdf",
                        "file_size": app_module.MAX_FILE_SIZE_BYTES + 1,
                    },
                )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json()["error"],
            "File is larger than 25 MB. Please compress it and upload again.",
        )

    def test_upload_entity_too_large_redirects_with_friendly_flash(self):
        self.assertEqual(
            app_module.app.config["MAX_CONTENT_LENGTH"],
            25 * 1024 * 1024,
        )
        with app_module.app.test_request_context("/upload", method="POST"):
            response = app_module.app.handle_http_exception(RequestEntityTooLarge())

            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.headers["Location"], "/upload")
            self.assertEqual(
                app_module.session.get("_flashes"),
                [(
                    "error",
                    "File is larger than 25 MB. Please compress it and upload again.",
                )],
            )

    def test_valid_metadata_submission_inserts_note_and_redirects(self):
        user = SimpleNamespace(
            id=42,
            full_name="Ada Student",
            email="student@example.com",
            role="student",
        )
        subject = SimpleNamespace(id=12, code="CS101", branch_code="CE")
        module = SimpleNamespace(id=7)
        subject_query = Mock()
        subject_query.filter_by.return_value.all.return_value = [subject]
        module_query = Mock()
        module_query.filter_by.return_value.first.return_value = module
        note_query = Mock()
        note_query.filter_by.return_value.first.return_value = None
        storage_path = f"notes/{'a' * 32}.pdf"
        document_metadata = {
            "original_filename": "systems.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
            "file_hash": "f" * 64,
            "page_count": 2,
            "extracted_text": "Systems fundamentals",
        }
        cached_content = {"summary_text": None, "flashcards_json": None}
        added_notes = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(
                    app_module,
                    "curriculum_subject_catalog",
                    return_value=self.subject_catalog,
                ),
                patch.object(app_module, "consume_rate_limit", return_value=None),
                patch.object(app_module, "subject_choices_for", return_value=[
                    self.subject_catalog["CV"]["Sem 5"][0]
                ]),
                patch.object(app_module.Subject, "query", subject_query),
                patch.object(app_module.Module, "query", module_query),
                patch.object(app_module.Note, "query", note_query),
                patch.object(app_module, "verify_note_upload", return_value=storage_path),
                patch.object(
                    app_module, "extract_document_text", return_value=document_metadata
                ),
                patch.object(app_module, "find_cached_content", return_value=cached_content),
                patch.object(
                    app_module,
                    "create_pdf_url",
                    return_value="https://storage.example.test/systems.pdf",
                ),
                patch.object(app_module, "insert_note_record") as insert_remote_record,
                patch.object(app_module, "fulfill_matching_note_requests"),
                patch.object(app_module, "log_note_activity"),
                patch.object(app_module, "log_user_activity") as log_user_activity,
                patch.object(
                    app_module.NoteRequest,
                    "query",
                    Mock(filter_by=Mock(return_value=Mock(all=Mock(return_value=[])))),
                ),
                patch.object(app_module.db.session, "add", side_effect=added_notes.append),
                patch.object(
                    app_module.db.session,
                    "flush",
                    side_effect=lambda: setattr(added_notes[-1], "id", 99),
                ),
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/upload",
                    data={
                        "branch": "CV",
                        "semester": "5",
                        "subject_code": "CS101",
                        "module_number": "Module 1",
                        "resource_type": "Study Notes",
                        "title": "Systems Fundamentals",
                        "description": "Class notes",
                        "storage_path": storage_path,
                    },
                )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/notes/99/view")
        self.assertEqual(len(added_notes), 1)
        note = added_notes[0]
        self.assertEqual(note.title, "Systems Fundamentals")
        self.assertEqual(note.description, "Class notes")
        self.assertEqual(note.module_id, module.id)
        self.assertEqual(note.user_id, user.id)
        self.assertEqual(note.file_path, storage_path)
        self.assertEqual(note.subject_code, "CS101")
        self.assertEqual(note.resource_type, "Study Notes")
        self.assertEqual(note.original_filename, "systems.pdf")
        insert_remote_record.assert_called_once_with(
            note, user, "Systems fundamentals", cached_content
        )
        commit.assert_called_once()
        log_user_activity.assert_called_once_with(
            user,
            "upload_note",
            "Systems Fundamentals",
        )
