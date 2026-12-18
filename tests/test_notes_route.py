import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class NotesRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "local_user_id": 1,
                    "full_name": "Test Student",
                    "branch": "CE",
                    "semester": 5,
                    "section": "A",
                    "logged_in": True,
                }
            )

    @staticmethod
    def notes_query(notes):
        query = Mock()
        query.filter_by.return_value = query
        query.filter.return_value = query
        query.order_by.return_value = query
        query.options.return_value = query
        query.limit.return_value = query
        query.all.return_value = notes
        return query

    def render_notes(self, notes, url="/notes"):
        user = SimpleNamespace(id=1)
        query = self.notes_query(notes)
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "curriculum_subject_catalog", return_value={}),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                return self.client.get(url)

    @staticmethod
    def note_record():
        return SimpleNamespace(
            id=42,
            title="Structural Analysis",
            description="Course study notes",
            resource_type="Study Notes",
            upvotes=3,
            subject_code="B25CE101",
            module_number="Module 1",
            branch="CE",
            semester="Sem 5",
            exam_year=None,
            downloads=5,
            average_rating=4.5,
            rating_count=2,
            is_verified=True,
            user_id=2,
            page_count=24,
            file_size=1024 * 1024,
            content_type="application/pdf",
            file_path="notes/structural-analysis.pdf",
            original_filename="structural-analysis.pdf",
        )

    def test_find_notes_keeps_search_filters_and_empty_state(self):
        response = self.render_notes([], "/find-notes?q=signal+processing")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Discover Your Learning Resources", html)
        self.assertIn('placeholder="Search by subject, module, topic or keyword..."', html)
        self.assertIn('name="q"', html)
        for field in ("branch", "semester", "subject_code", "module_number", "resource_type", "sort"):
            self.assertIn(f'name="{field}"', html)
        self.assertIn('value="signal processing"', html)
        self.assertIn("No Notes Found", html)
        self.assertIn("Try adjusting your search or filters to discover more resources.", html)

    def test_note_card_preserves_read_download_and_upvote_actions(self):
        response = self.render_notes([self.note_record()])

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Structural Analysis", html)
        self.assertIn("B25CE101 · CE · Sem 5", html)
        self.assertIn('href="/notes/42/view"', html)
        self.assertIn('href="/notes/download/42"', html)
        self.assertIn('data-note-id="42"', html)
        self.assertIn("5 downloads", html)

    def test_read_link_opens_note_detail(self):
        note = self.note_record()
        user = SimpleNamespace(id=1)
        rating_query = Mock()
        rating_query.filter_by.return_value.first.return_value = None
        scratchpad_query = Mock()
        scratchpad_query.filter_by.return_value.first.return_value = None
        upvote_query = Mock()
        upvote_query.filter_by.return_value.first.return_value = None

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module.Rating, "query", rating_query),
                patch.object(app_module.PersonalNote, "query", scratchpad_query),
                patch.object(app_module.Upvote, "query", upvote_query),
                patch.object(
                    app_module, "resolve_note_pdf_url", return_value="https://example.test/preview.pdf"
                ),
            ):
                response = self.client.get("/notes/42/view")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Structural Analysis", response.data)
        self.assertIn(b"https://example.test/preview.pdf", response.data)
        self.assertIn(b"/notes/download/42", response.data)

    def test_download_link_returns_file_and_counts_download(self):
        note = self.note_record()
        user = SimpleNamespace(id=1)

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "download_pdf", return_value=b"%PDF-test"),
                patch.object(app_module.db.session, "commit"),
            ):
                response = self.client.get("/notes/download/42")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"%PDF-test")
        self.assertIn("attachment; filename=structural-analysis.pdf", response.headers["Content-Disposition"])
        self.assertEqual(note.downloads, 6)
