import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services import note_rating_service


class NoteRatingServiceTests(unittest.TestCase):
    def test_rating_reads_gracefully_handle_missing_supabase_table(self):
        with patch.object(
            note_rating_service,
            "_client",
            side_effect=RuntimeError("table unavailable"),
        ):
            self.assertEqual(
                note_rating_service.get_note_rating_summaries([12], "auth-user"),
                {},
            )

    def test_save_rating_upserts_by_note_and_user_and_returns_updated_summary(self):
        client = Mock()
        table = client.table.return_value
        read_query = table.select.return_value
        read_query.in_.return_value = read_query
        read_query.range.return_value = read_query
        read_query.execute.return_value = SimpleNamespace(data=[
            {"note_id": 12, "user_id": "auth-user", "rating": 5},
            {"note_id": 12, "user_id": "another-user", "rating": 4},
        ])

        with patch.object(note_rating_service, "_client", return_value=client):
            summary = note_rating_service.save_note_rating(
                12,
                "auth-user",
                "student@example.com",
                5,
                review_text="Excellent summary",
                reviewer_name="Grace Hopper",
            )

        table.upsert.assert_called_once_with(
            {
                "note_id": 12,
                "user_id": "auth-user",
                "user_email": "student@example.com",
                "rating": 5,
                "review_text": "Excellent summary",
                "reviewer_name": "Grace Hopper",
            },
            on_conflict="note_id,user_id",
        )
        self.assertEqual(summary, {
            "average_rating": 4.5,
            "rating_count": 2,
            "user_rating": 5,
            "rating_breakdown": {1: 0, 2: 0, 3: 0, 4: 1, 5: 1},
        })

    def test_get_note_reviews_returns_newest_supabase_records(self):
        client = Mock()
        query = client.table.return_value.select.return_value
        query.eq.return_value = query
        query.order.return_value = query
        query.range.return_value = query
        reviews = [{
            "note_id": 12,
            "user_id": "reviewer",
            "reviewer_name": "Grace Hopper",
            "rating": 5,
            "review_text": "Very clear.",
            "created_at": "2026-12-20T12:00:00+00:00",
        }]
        query.execute.return_value = SimpleNamespace(data=reviews)

        with patch.object(note_rating_service, "_client", return_value=client):
            self.assertEqual(note_rating_service.get_note_reviews(12), reviews)

        query.order.assert_called_once_with("created_at", desc=True)

    def test_contributor_summary_averages_ratings_received_by_their_notes(self):
        client = Mock()
        notes_table = Mock()
        notes_query = notes_table.select.return_value
        notes_query.in_.return_value = notes_query
        notes_query.eq.return_value = notes_query
        notes_query.range.return_value = notes_query
        notes_query.execute.return_value = SimpleNamespace(data=[
            {"note_id": 12, "uploader_email": "Grace@Example.com"},
            {"note_id": 13, "uploader_email": "Grace@Example.com"},
        ])

        ratings_table = Mock()
        ratings_query = ratings_table.select.return_value
        ratings_query.in_.return_value = ratings_query
        ratings_query.range.return_value = ratings_query
        ratings_query.execute.return_value = SimpleNamespace(data=[
            {"note_id": 12, "rating": 4},
            {"note_id": 13, "rating": 5},
        ])
        client.table.side_effect = lambda name: (
            notes_table if name == "note_ai_cache" else ratings_table
        )

        with patch.object(note_rating_service, "_client", return_value=client):
            summary = note_rating_service.get_contributor_rating_summaries([
                {"email": "Grace@Example.com"},
            ])

        self.assertEqual(summary, {
            "grace@example.com": {
                "average_rating": 4.5,
                "rating_count": 2,
            },
        })
        notes_query.in_.assert_called_once_with(
            "uploader_email",
            ["Grace@Example.com"],
        )
