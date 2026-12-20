import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services import note_repository


class NoteRepositoryContributorTests(unittest.TestCase):
    def setUp(self):
        with note_repository._PUBLIC_READ_CACHE_LOCK:
            note_repository._PUBLIC_READ_CACHE.clear()
        self.client = Mock()
        self.query = Mock()
        self.client.table.return_value = self.query
        self.query.select.return_value = self.query
        self.query.eq.return_value = self.query
        self.query.ilike.return_value = self.query
        self.query.in_.return_value = self.query
        self.query.range.return_value = self.query

    def test_uploader_lookup_reuses_exact_trimmed_case_insensitive_leaderboard_match(self):
        self.query.execute.return_value = SimpleNamespace(data=[
            {
                "note_id": 41,
                "uploader_name": "Yashas",
                "uploader_email": " VEDANTH@Example.edu ",
            },
            {
                "note_id": 42,
                "uploader_name": "Yashas",
                "uploader_email": "yashas.70195@gmail.com",
            },
            {
                "note_id": 43,
                "uploader_name": "Yashas",
                "uploader_email": " YASHAS.70195@GMAIL.COM ",
            },
        ])

        with patch.object(note_repository, "_client", return_value=self.client):
            result = note_repository.get_notes_for_uploader(
                " yashas.70195@gmail.com "
            )

        self.assertEqual(result, {"name": "Yashas", "note_ids": [42, 43]})
        self.query.select.assert_called_once_with(
            "note_id,uploader_name,uploader_email"
        )
        self.query.ilike.assert_not_called()
        self.assertEqual(
            [call.args for call in self.query.eq.call_args_list],
            [("is_active", True)],
        )

    def test_insert_note_record_matches_supabase_cache_columns(self):
        note = SimpleNamespace(
            id=41,
            title="Data Structures",
            file_hash="a" * 64,
            file_path="notes/" + "b" * 32 + ".pdf",
            original_filename="data-structures.pdf",
            content_type="application/pdf",
        )
        user = SimpleNamespace(full_name="Vedanth", email="vedanth@example.edu")
        cached_content = {
            "summary_text": "A concise summary",
            "flashcards_json": [{"question": "Q", "answer": "A"}],
        }

        with patch.object(note_repository, "_client", return_value=self.client):
            note_repository.insert_note_record(
                note, user, "Extracted text", cached_content
            )

        self.client.table.assert_called_once_with("note_ai_cache")
        record = self.query.upsert.call_args.args[0]
        self.query.upsert.assert_called_once_with(
            record,
            on_conflict="note_id",
        )
        self.query.insert.assert_not_called()
        self.assertEqual(
            set(record),
            {
                "note_id",
                "title",
                "file_hash",
                "storage_path",
                "file_name",
                "content_type",
                "extracted_text",
                "summary_text",
                "flashcards_json",
                "uploader_name",
                "uploader_email",
                "is_active",
            },
        )
        self.assertIsInstance(record["note_id"], int)
        self.assertIsInstance(record["storage_path"], str)
        self.assertIsInstance(record["file_hash"], str)
        self.assertIsInstance(record["title"], str)
        self.assertIsInstance(record["content_type"], str)
        self.assertIsInstance(record["flashcards_json"], list)
        self.assertIsInstance(record["is_active"], bool)
        self.assertNotIn("drive_file_id", record)

    def test_active_catalog_lists_shared_upload_metadata_from_note_ai_cache(self):
        self.query.execute.return_value = SimpleNamespace(data=[{
            "note_id": 804,
            "title": "Shared Supabase Notes",
            "storage_path": "notes/" + "a" * 32 + ".pdf",
            "file_name": "shared-notes.pdf",
            "content_type": "application/pdf",
            "file_hash": "b" * 64,
            "uploader_name": "Another Student",
            "uploader_email": "another@example.edu",
            "is_active": True,
        }])

        with (
            patch.object(note_repository, "_client", return_value=self.client),
            patch.object(note_repository, "_note_upload_activity_index", return_value={}),
        ):
            result = note_repository.get_active_note_records()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["note_id"], 804)
        self.assertEqual(result[0]["storage_path"], "notes/" + "a" * 32 + ".pdf")
        self.client.table.assert_called_with("note_ai_cache")
        self.query.select.assert_called_once_with(
            "note_id,title,storage_path,file_name,content_type,file_hash,"
            "uploader_name,uploader_email,is_active"
        )
        self.query.eq.assert_called_once_with("is_active", True)

    def test_cache_read_failure_returns_empty_optional_content(self):
        with patch.object(
            note_repository,
            "_client",
            side_effect=RuntimeError("cache unavailable"),
        ):
            result = note_repository.find_cached_content("a" * 64)

        self.assertEqual(
            result,
            {"summary_text": None, "flashcards_json": None},
        )

    def test_cache_write_failure_does_not_raise(self):
        with patch.object(
            note_repository,
            "_client",
            side_effect=RuntimeError("cache unavailable"),
        ):
            note_repository.update_cached_content(
                "a" * 64,
                "summary_text",
                "Generated summary",
            )

    def test_leaderboard_counts_only_real_active_note_records(self):
        self.query.execute.return_value = SimpleNamespace(data=[
            {
                "note_id": 41,
                "uploader_name": "Shashank",
                "uploader_email": "shashank@example.edu",
            },
            {
                "note_id": 42,
                "uploader_name": "Shashank",
                "uploader_email": "shashank@example.edu",
            },
            {
                "note_id": 43,
                "uploader_name": "Vedanth",
                "uploader_email": "vedanth@example.edu",
            },
            {
                "note_id": None,
                "uploader_name": "Stale cache",
                "uploader_email": "stale@example.edu",
            },
        ])

        with patch.object(note_repository, "_client", return_value=self.client):
            result = note_repository.top_contributors()

        self.assertEqual(
            result,
            [
                {
                    "name": "Shashank",
                    "email": "shashank@example.edu",
                    "upload_count": 2,
                    "avatar_url": None,
                },
                {
                    "name": "Vedanth",
                    "email": "vedanth@example.edu",
                    "upload_count": 1,
                    "avatar_url": None,
                },
            ],
        )
        self.query.eq.assert_called_once_with("is_active", True)

    def test_active_note_count_includes_available_notes_without_uploader_identity(self):
        self.query.execute.return_value = SimpleNamespace(data=[
            {"note_id": 41},
            {"note_id": 42},
            {"note_id": 42},
            {"note_id": None},
        ])

        with patch.object(note_repository, "_client", return_value=self.client):
            result = note_repository.count_active_notes()

        self.assertEqual(result, 2)
        self.client.table.assert_called_once_with("note_ai_cache")
        self.query.select.assert_called_once_with("note_id")
        self.query.eq.assert_called_once_with("is_active", True)

    def test_leaderboard_includes_profile_avatar_urls(self):
        self.query.execute.side_effect = [
            SimpleNamespace(data=[
                {
                    "note_id": 41,
                    "uploader_name": "Shashank",
                    "uploader_email": "shashank@example.edu",
                },
            ]),
            SimpleNamespace(data=[
                {
                    "email": "shashank@example.edu",
                    "avatar_url": "https://example.test/avatar.png?v=123",
                },
            ]),
        ]

        with patch.object(note_repository, "_client", return_value=self.client):
            contributors = note_repository.top_contributors()

        self.assertEqual(
            contributors[0]["avatar_url"],
            "https://example.test/avatar.png?v=123",
        )
        self.query.in_.assert_called_once_with(
            "email",
            ["shashank@example.edu"],
        )

    def test_leaderboard_includes_all_fifty_active_students(self):
        self.query.execute.return_value = SimpleNamespace(data=[
            {
                "note_id": note_id,
                "uploader_name": f"Student {note_id}",
                "uploader_email": f"student{note_id}@example.edu",
            }
            for note_id in range(1, 51)
        ])

        with patch.object(note_repository, "_client", return_value=self.client):
            contributors = note_repository.top_contributors()

        self.assertEqual(len(contributors), 50)
        self.assertEqual(
            {contributor["email"] for contributor in contributors},
            {f"student{note_id}@example.edu" for note_id in range(1, 51)},
        )


if __name__ == "__main__":
    unittest.main()
