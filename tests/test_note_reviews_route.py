import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class NoteReviewsRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.user = SimpleNamespace(
            id=1,
            auth_user_id="reviewer-auth-id",
            full_name="Test Reviewer",
            email="reviewer@example.com",
        )
        self.note = SimpleNamespace(
            id=42,
            title="Structural Analysis",
            subject_code="B25CE101",
            module_number="Module 1",
            branch="CE",
            semester="Sem 5",
            uploader_email="uploader@example.com",
            user_id=2,
            is_verified=True,
        )
        with self.client.session_transaction() as browser_session:
            browser_session.update({
                "user_id": "reviewer-auth-id",
                "email": "reviewer@example.com",
                "local_user_id": 1,
                "logged_in": True,
            })

    def test_review_page_has_blank_clickable_stars_and_review_summary(self):
        reviews = [{
            "reviewer_name": "A Student",
            "user_email": "student@example.com",
            "rating": 4,
            "review_text": "Clear and useful.",
            "created_at": "2026-12-20T12:00:00+00:00",
        }]
        summary = {
            "average_rating": 4.0,
            "rating_count": 1,
            "user_rating": 0,
            "rating_breakdown": {1: 0, 2: 0, 3: 0, 4: 1, 5: 0},
        }
        with (
            patch.object(app_module, "get_current_user", return_value=self.user),
            patch.object(app_module, "_get_note_for_request", return_value=self.note),
            patch.object(app_module, "get_note_rating_summaries", return_value={42: summary}),
            patch.object(app_module, "get_note_reviews", return_value=reviews),
        ):
            response = self.client.get("/notes/42/reviews")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertEqual(html.count("data-review-star="), 5)
        self.assertIn("4.0", html)
        self.assertIn("1 review", html)
        self.assertIn("Clear and useful.", html)
        self.assertNotIn("is-selected", html)

    def test_review_submission_saves_rating_comment_and_reviewer_identity(self):
        with (
            patch.object(app_module, "get_current_user", return_value=self.user),
            patch.object(app_module, "_get_note_for_request", return_value=self.note),
            patch.object(app_module, "save_note_rating") as save_rating,
        ):
            response = self.client.post(
                "/notes/42/reviews",
                data={"rating": "5", "review_text": "Very helpful."},
            )

        self.assertEqual(response.status_code, 302)
        save_rating.assert_called_once_with(
            42,
            "reviewer-auth-id",
            "reviewer@example.com",
            5,
            review_text="Very helpful.",
            reviewer_name="Test Reviewer",
        )

    def test_unverified_note_is_available_to_its_uploader(self):
        self.note.is_verified = False
        self.note.user_id = 2
        self.note.uploader_email = self.user.email
        with (
            patch.object(app_module, "get_current_user", return_value=self.user),
            patch.object(app_module, "_get_note_for_request", return_value=self.note),
            patch.object(app_module, "get_note_rating_summaries", return_value={}),
            patch.object(app_module, "get_note_reviews", return_value=[]),
        ):
            response = self.client.get("/notes/42/reviews")

        self.assertEqual(response.status_code, 200)

    def test_unverified_note_is_available_to_teachers_and_admins(self):
        self.note.is_verified = False
        for role in ("teacher", "admin"):
            user = SimpleNamespace(
                id=1,
                auth_user_id="staff-auth-id",
                full_name="Staff User",
                email="staff@example.com",
                role=role,
            )
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "_get_note_for_request", return_value=self.note),
                patch.object(app_module, "get_note_rating_summaries", return_value={}),
                patch.object(app_module, "get_note_reviews", return_value=[]),
            ):
                response = self.client.get("/notes/42/reviews")

            self.assertEqual(response.status_code, 200, role)

    def test_missing_note_flashes_message_and_redirects_to_find_notes(self):
        with patch.object(app_module, "_get_note_for_request", return_value=None):
            response = self.client.get("/notes/404/reviews")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/find-notes"))
        with self.client.session_transaction() as browser_session:
            self.assertIn(
                ("error", "That note could not be found."),
                browser_session.get("_flashes", []),
            )


if __name__ == "__main__":
    unittest.main()
