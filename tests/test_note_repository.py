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
        self.query.limit.return_value = self.query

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

    def test_user_id_lookup_resolves_notes_without_exposing_email(self):
        profile_query = Mock()
        profile_query.select.return_value = profile_query
        profile_query.eq.return_value = profile_query
        profile_query.limit.return_value = profile_query
        profile_query.execute.return_value = SimpleNamespace(data=[{
            "email": "yashas@example.edu",
            "full_name": "Yashas",
        }])
        notes_query = Mock()
        notes_query.select.return_value = notes_query
        notes_query.eq.return_value = notes_query
        notes_query.range.return_value = notes_query
        notes_query.execute.return_value = SimpleNamespace(data=[{
            "note_id": 42,
            "uploader_name": "Yashas",
            "uploader_email": "Yashas@Example.edu",
        }])
        client = Mock()
        client.table.side_effect = lambda name: (
            profile_query if name == "user_profiles" else notes_query
        )

        with patch.object(note_repository, "_client", return_value=client):
            result = note_repository.get_notes_for_user_id("profile-42")

        self.assertEqual(result, {"name": "Yashas", "note_ids": [42]})
        profile_query.eq.assert_called_once_with("user_id", "profile-42")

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
            "mind_map_json": {"title": "Map", "branches": []},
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
                "mind_map_json",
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
        self.assertIsInstance(record["mind_map_json"], dict)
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
            {
                "summary_text": None,
                "flashcards_json": None,
                "mind_map_json": None,
            },
        )

    def test_find_cached_content_reads_mind_map_json(self):
        mind_map = {"title": "Map", "branches": []}
        self.query.execute.return_value = SimpleNamespace(data=[{
            "summary_text": None,
            "flashcards_json": None,
            "mind_map_json": mind_map,
        }])

        with patch.object(note_repository, "_client", return_value=self.client):
            result = note_repository.find_cached_content("a" * 64)

        self.assertEqual(result["mind_map_json"], mind_map)
        self.query.select.assert_called_once_with(
            "summary_text,flashcards_json,mind_map_json"
        )

    def test_cache_write_accepts_mind_map_json(self):
        with patch.object(note_repository, "_client", return_value=self.client):
            note_repository.update_cached_content(
                "a" * 64,
                "mind_map_json",
                {"title": "Map", "branches": []},
            )

        self.query.update.assert_called_once_with({
            "mind_map_json": {"title": "Map", "branches": []},
        })

    def test_fallback_flashcards_are_read_and_saved_by_note_and_user_ids(self):
        flashcards = [{"question": "Q", "answer": "A"}]
        self.query.execute.return_value = SimpleNamespace(data=[{
            "flashcards_json": flashcards,
        }])

        with patch.object(note_repository, "_client", return_value=self.client):
            cached = note_repository.find_fallback_flashcards(42, 7)
            note_repository.save_fallback_flashcards(42, 7, flashcards)

        self.assertEqual(cached, flashcards)
        self.client.table.assert_called_with("note_flashcard_fallback_cache")
        self.query.upsert.assert_called_once_with(
            {
                "note_id": 42,
                "user_id": "7",
                "flashcards_json": flashcards,
            },
            on_conflict="note_id,user_id",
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
                    "upload_count": 2,
                    "note_ids": [41, 42],
                    "user_id": "",
                    "branch": "",
                    "semester": None,
                    "section": "",
                    "avatar_url": None,
                    "is_verified": False,
                    "role": "student",
                },
                {
                    "name": "Vedanth",
                    "upload_count": 1,
                    "note_ids": [43],
                    "user_id": "",
                    "branch": "",
                    "semester": None,
                    "section": "",
                    "avatar_url": None,
                    "is_verified": False,
                    "role": "student",
                },
            ],
        )
        self.assertTrue(all("email" not in contributor for contributor in result))
        self.assertTrue(all("@" not in contributor["name"] for contributor in result))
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
                    "user_id": "profile-41",
                    "full_name": "Shashank Rao",
                    "branch": "CSE",
                    "semester": 2,
                    "section": "A",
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
        self.assertEqual(contributors[0]["name"], "Shashank Rao")
        self.assertEqual(contributors[0]["user_id"], "profile-41")
        self.assertEqual(
            (contributors[0]["branch"], contributors[0]["semester"],
             contributors[0]["section"]),
            ("CSE", 2, "A"),
        )
        self.assertNotIn("email", contributors[0])
        self.query.in_.assert_called_once_with(
            "email",
            ["shashank@example.edu"],
        )

    def test_leaderboard_resolves_profile_with_trimmed_case_insensitive_email(self):
        self.query.execute.side_effect = [
            SimpleNamespace(data=[{
                "note_id": 41,
                "uploader_name": "Shashank",
                "uploader_email": " SHASHANK@EXAMPLE.EDU ",
            }]),
            SimpleNamespace(data=[]),
            SimpleNamespace(data=[{
                "user_id": "profile-41",
                "email": "shashank@example.edu",
                "full_name": "Shashank Rao",
                "branch": "CSE",
                "semester": 2,
                "section": "A",
            }]),
        ]

        with patch.object(note_repository, "_client", return_value=self.client):
            contributors = note_repository.top_contributors()

        self.assertEqual(contributors[0]["user_id"], "profile-41")
        self.assertEqual(contributors[0]["name"], "Shashank Rao")
        self.assertEqual(contributors[0]["branch"], "CSE")
        self.assertNotIn("email", contributors[0])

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
        self.assertTrue(all("email" not in contributor for contributor in contributors))


if __name__ == "__main__":
    unittest.main()
