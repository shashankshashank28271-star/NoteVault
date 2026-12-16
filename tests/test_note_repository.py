import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services import note_repository


class NoteRepositoryContributorTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.query = Mock()
        self.client.table.return_value = self.query
        self.query.select.return_value = self.query
        self.query.eq.return_value = self.query
        self.query.range.return_value = self.query

    def test_contributor_filter_returns_all_active_note_ids_and_name(self):
        self.query.execute.return_value = SimpleNamespace(data=[
            {"note_id": 41, "uploader_name": "Vedanth"},
            {"note_id": 42, "uploader_name": "Vedanth"},
        ])

        with patch.object(note_repository, "_client", return_value=self.client):
            result = note_repository.get_notes_for_uploader("vedanth@example.edu")

        self.assertEqual(result, {"name": "Vedanth", "note_ids": [41, 42]})
        self.query.select.assert_called_once_with("note_id,uploader_name")
        self.assertEqual(
            [call.args for call in self.query.eq.call_args_list],
            [
                ("uploader_email", "vedanth@example.edu"),
                ("is_active", True),
            ],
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
                },
                {
                    "name": "Vedanth",
                    "email": "vedanth@example.edu",
                    "upload_count": 1,
                },
            ],
        )
        self.query.eq.assert_called_once_with("is_active", True)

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
