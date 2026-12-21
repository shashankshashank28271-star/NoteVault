import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class NoteLookupTests(unittest.TestCase):
    def test_string_id_is_normalized_for_local_sqlite_lookup(self):
        local_note = SimpleNamespace(id=4)
        with (
            app_module.app.app_context(),
            patch.object(app_module.db.session, "get", return_value=local_note) as get_note,
            patch.object(app_module, "get_active_note_records") as get_catalog,
        ):
            result = app_module._get_note_for_request("4")

        self.assertIs(result, local_note)
        get_note.assert_called_once_with(app_module.Note, 4)
        get_catalog.assert_not_called()

    def test_string_catalog_id_matches_find_notes_catalog_records(self):
        record = {
            "note_id": "4",
            "title": "Shared note",
            "storage_path": "notes/shared-note.pdf",
            "file_name": "shared-note.pdf",
            "content_type": "application/pdf",
            "uploader_email": "uploader@example.com",
            "is_active": True,
        }
        with (
            app_module.app.app_context(),
            patch.object(app_module.db.session, "get", return_value=None),
            patch.object(app_module, "get_active_note_records", return_value=[record]),
        ):
            result = app_module._get_note_for_request(4)

        self.assertEqual(result.id, 4)
        self.assertEqual(result.title, "Shared note")
        self.assertEqual(result.uploader_email, "uploader@example.com")
        self.assertTrue(result.is_remote_catalog_record)

    def test_invalid_note_id_does_not_query_either_store(self):
        with (
            app_module.app.app_context(),
            patch.object(app_module.db.session, "get") as get_note,
            patch.object(app_module, "get_active_note_records") as get_catalog,
        ):
            result = app_module._get_note_for_request("not-an-id")

        self.assertIsNone(result)
        get_note.assert_not_called()
        get_catalog.assert_not_called()


if __name__ == "__main__":
    unittest.main()
