import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module
from services import note_repository


class NotesRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.catalog_records = []
        self.catalog_patcher = patch.object(
            app_module,
            "get_active_note_records",
            side_effect=lambda: self.catalog_records,
        )
        self.catalog_patcher.start()
        self.addCleanup(self.catalog_patcher.stop)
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

    def render_notes(self, notes, url="/notes", catalog_records=None):
        user = SimpleNamespace(id=1)
        if catalog_records is not None:
            self.catalog_records = catalog_records
        query = self.notes_query(notes)
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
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
            uploader_role="student",
            uploader=SimpleNamespace(full_name="Test Uploader"),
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
            created_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
        )

    def test_public_note_id_cache_reuses_only_short_lived_identifiers(self):
        cache_key = ("test-public-note-ids", id(self))
        loads = []
        loader = lambda: loads.append(True) or [SimpleNamespace(id=42)]

        with app_module._NOTE_CATALOG_CACHE_LOCK:
            app_module._NOTE_CATALOG_CACHE.pop(cache_key, None)
        first_ids, first_notes = app_module._cached_public_note_ids(cache_key, loader)
        second_ids, second_notes = app_module._cached_public_note_ids(cache_key, loader)
        app_module._clear_public_note_cache()

        self.assertEqual(first_ids, [42])
        self.assertEqual(first_notes[0].id, 42)
        self.assertEqual(second_ids, [42])
        self.assertIsNone(second_notes)
        self.assertEqual(len(loads), 1)

    def test_find_notes_uses_dropdown_filters_and_empty_state(self):
        response = self.render_notes([], "/find-notes?note_type=student_note")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Find Notes", html)
        self.assertIn('aria-label="Breadcrumb"', html)
        self.assertIn('class="notes-header-filters"', html)
        self.assertIn('class="notes-search-button"', html)
        self.assertIn('<button type="submit" class="notes-search-button">Search</button>', html)
        self.assertNotIn('class="notes-upload-button"', html)
        self.assertLess(
            html.index('class="notes-workspace-header"'),
            html.index('id="branchFilter"'),
        )
        self.assertNotIn('type="search"', html)
        self.assertNotIn('name="q"', html)
        self.assertIn("All types", html)
        for field in ("branch", "semester", "subject", "note_type", "module_number", "sort"):
            self.assertIn(f'name="{field}"', html)
        self.assertIn('value="student_note" selected', html)
        self.assertIn("No Notes Found", html)
        self.assertIn("Try adjusting your filters to discover more resources.", html)

    def test_note_filters_apply_subject_semester_and_note_type(self):
        note = self.note_record()
        note.uploader_role = "teacher"
        user = SimpleNamespace(id=1, branch_code="CSE")
        query = self.notes_query([note])
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []
        catalog = {
            "CSE": {
                "Sem 5": [{"code": "B25CE101", "name": "Structural Analysis"}],
            },
            "AIML": {
                "Sem 5": [{"code": "B25CE999", "name": "Structural Analysis"}],
            },
        }

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "curriculum_subject_catalog", return_value=catalog),
                patch.object(
                    app_module,
                    "subject_choices_for",
                    return_value=catalog["CSE"]["Sem 5"],
                ),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                response = self.client.get(
                    "/notes?branch=CSE&semester=Sem+5&subject=B25CE101"
                    "&note_type=FACULTY+NOTE&q=ignored"
                )

        self.assertEqual(response.status_code, 200)
        query.filter_by.assert_any_call(semester="Sem 5")
        filter_sql = " ".join(
            str(argument.compile(compile_kwargs={"literal_binds": True}))
            for call in query.filter.call_args_list
            for argument in call.args
        )
        self.assertIn("faculty_note\" selected", response.get_data(as_text=True))
        self.assertIn("lower(trim(notes.uploader_role))", filter_sql)
        self.assertIn("lower(trim(notes.resource_type))", filter_sql)
        self.assertIn("study notes", filter_sql)
        self.assertIn("B25CE101", filter_sql)
        self.assertIn("B25CE999", filter_sql)

    def test_note_card_preserves_read_download_and_upvote_actions(self):
        response = self.render_notes([self.note_record()])

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Structural Analysis", html)
        self.assertIn("Sem 5", html)
        self.assertIn("B25CE101", html)
        self.assertIn("CE", html)
        self.assertIn("Uploaded by: <strong>Test Uploader</strong>", html)
        self.assertIn("Student Note", html)
        self.assertIn('href="/notes/42/view"', html)
        self.assertIn('href="/notes/download/42"', html)
        self.assertIn('data-ai-action="summary"', html)
        self.assertIn("Summarize", html)
        self.assertIn('data-note-id="42"', html)
        self.assertIn('data-note-subject="B25CE101"', html)
        self.assertIn('data-note-module="Module 1"', html)
        self.assertIn('data-note-description="Course study notes"', html)
        self.assertIn("Write a Review", html)
        self.assertIn('href="/notes/42/reviews"', html)
        self.assertIn('data-ai-action="mind-map"', html)

        faculty_note = self.note_record()
        faculty_note.uploader_role = "teacher"
        faculty_response = self.render_notes([faculty_note])
        self.assertIn(
            "Faculty Note",
            faculty_response.get_data(as_text=True),
        )

    def test_remote_supabase_catalog_note_is_listed_without_a_local_note_row(self):
        response = self.render_notes(
            [],
            catalog_records=[{
                "note_id": 804,
                "title": "Shared Supabase Notes",
                "storage_path": "notes/" + "a" * 32 + ".pdf",
                "file_name": "shared-notes.pdf",
                "content_type": "application/pdf",
                "uploader_name": "Another Student",
                "uploader_email": "another@example.edu",
                "is_active": True,
            }],
        )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Shared Supabase Notes", html)
        self.assertIn("Uploaded by: <strong>Another Student</strong>", html)
        self.assertIn('href="/notes/804/view"', html)
        self.assertIn('href="/notes/download/804"', html)

    def test_uploader_filter_shows_contributor_banner_and_clear_link(self):
        note = self.note_record()
        note.is_verified = False
        user = SimpleNamespace(id=1, branch_code="CSE")
        query = self.notes_query([note])
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "get_notes_for_uploader", return_value={
                    "name": "Grace Hopper",
                    "note_ids": [42],
                }) as get_uploader,
                patch.object(app_module, "curriculum_subject_catalog", return_value={}),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                response = self.client.get("/notes?uploader=grace%40example.com")

        self.assertEqual(response.status_code, 200)
        get_uploader.assert_called_once_with("grace@example.com")
        html = response.get_data(as_text=True)
        self.assertIn("Showing notes uploaded by <strong>Grace Hopper</strong>", html)
        self.assertIn("Clear filter", html)
        self.assertIn('name="uploader" value="grace@example.com"', html)
        self.assertIn('href="/notes"', html)
        self.assertEqual(len(query.filter.call_args_list), 1)
        self.assertNotIn("branch", str(query.filter.call_args_list[0].args[0]))
        query.filter_by.assert_not_called()
        self.assertIn("Structural Analysis", html)

    def test_yashas_contributor_view_notes_returns_two_active_notes(self):
        note_repository._invalidate_public_read_cache()
        self.addCleanup(note_repository._invalidate_public_read_cache)
        cache_rows = [
            {
                "note_id": 420,
                "uploader_name": "Yashas",
                "uploader_email": "Yashas.70195@gmail.com",
            },
            {
                "note_id": 421,
                "uploader_name": "Yashas",
                "uploader_email": " yashas.70195@gmail.com ",
            },
        ]

        class SupabaseQuery:
            def __init__(self, table_name):
                self.table_name = table_name
                self.used_ilike = False

            def select(self, *_args):
                return self

            def eq(self, *_args):
                return self

            def ilike(self, *_args):
                self.used_ilike = True
                return self

            def range(self, *_args):
                return self

            def in_(self, *_args):
                return self

            def execute(self):
                if self.table_name != "note_ai_cache" or self.used_ilike:
                    return SimpleNamespace(data=[])
                return SimpleNamespace(data=cache_rows)

        supabase_client = SimpleNamespace(
            table=lambda table_name: SupabaseQuery(table_name)
        )
        first_note = self.note_record()
        first_note.id = 420
        first_note.title = "Yashas Note One"
        first_note.is_verified = False
        second_note = self.note_record()
        second_note.id = 421
        second_note.title = "Yashas Note Two"
        second_note.is_verified = False
        query = self.notes_query([first_note, second_note])

        def filter_notes(expression):
            rendered_filter = str(
                expression.compile(compile_kwargs={"literal_binds": True})
            )
            query.all.return_value = [
                note
                for note in (first_note, second_note)
                if str(note.id) in rendered_filter
            ]
            return query

        query.filter.side_effect = filter_notes
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(note_repository, "_client", return_value=supabase_client),
                patch.object(app_module, "get_current_user", return_value=SimpleNamespace(id=1)),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "curriculum_subject_catalog", return_value={}),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                contributors = note_repository.top_contributors()
                response = self.client.get(
                    "/notes?uploader=yashas.70195@gmail.com"
                )

        self.assertNotIn("email", contributors[0])
        self.assertEqual(contributors[0]["upload_count"], 2)
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Yashas Note One", html)
        self.assertIn("Yashas Note Two", html)
        query.filter_by.assert_not_called()

    def test_contributor_profile_id_filter_shows_notes_without_email_parameter(self):
        note = self.note_record()
        note.is_verified = False
        query = self.notes_query([note])
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=SimpleNamespace(id=1)),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "get_notes_for_user_id", return_value={
                    "name": "Grace Hopper",
                    "note_ids": [42],
                }) as get_user_notes,
                patch.object(app_module, "curriculum_subject_catalog", return_value={}),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                response = self.client.get("/notes?uploader_id=profile-42")

        self.assertEqual(response.status_code, 200)
        get_user_notes.assert_called_once_with("profile-42")
        html = response.get_data(as_text=True)
        self.assertIn('name="uploader_id" value="profile-42"', html)
        self.assertIn("Showing notes uploaded by <strong>Grace Hopper</strong>", html)
        self.assertIn("Structural Analysis", html)
        self.assertNotIn("uploader=grace", html)
        query.filter_by.assert_not_called()

    def test_explicit_branch_and_semester_filters_still_apply_to_uploader_notes(self):
        query = self.notes_query([self.note_record()])
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=1, branch_code="CSE"),
                ),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(
                    app_module,
                    "get_notes_for_uploader",
                    return_value={"name": "Yashas", "note_ids": [42]},
                ),
                patch.object(app_module, "curriculum_subject_catalog", return_value={}),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                response = self.client.get(
                    "/notes?uploader=yashas%40example.edu&branch=CV&semester=Sem+5"
                )

        self.assertEqual(response.status_code, 200)
        query.filter_by.assert_called_once_with(semester="Sem 5")
        self.assertEqual(len(query.filter.call_args_list), 2)

    def test_branch_filter_includes_shared_subject_codes_and_names_only(self):
        catalog = {
            "CSE": {
                "Sem 1": [
                    {"code": "B25MCS101", "name": "Calculus & Linear Algebra"},
                ],
            },
            "AIML": {
                "Sem 1": [
                    {"code": "B25MCS101", "name": "Common Course"},
                    {"code": "B25MCS999", "name": "Calculus and Linear Algebra"},
                    {"code": "B25CCS102", "name": "Chemistry for Smart Systems"},
                ],
            },
        }

        shared_scope = app_module.note_branch_filter(
            "CSE",
            catalog,
            include_shared_subjects=True,
        )
        shared_sql = str(shared_scope.compile(compile_kwargs={"literal_binds": True}))
        self.assertIn("B25MCS101", shared_sql)
        self.assertIn("B25MCS999", shared_sql)
        self.assertNotIn("B25CCS102", shared_sql)

        explicit_scope = app_module.note_branch_filter("AIML", catalog)
        explicit_sql = str(explicit_scope.compile(compile_kwargs={"literal_binds": True}))
        self.assertIn("AIML", explicit_sql)
        self.assertNotIn("B25MCS101", explicit_sql)
        self.assertIn("'CV', 'CE'", str(
            app_module.note_branch_filter("CE", {}).compile(
                compile_kwargs={"literal_binds": True}
            )
        ))

    def test_notes_default_to_all_branches_and_manual_branch_overrides_it(self):
        catalog = {
            "CSE": {
                "Sem 1": [{"code": "B25MCS101", "name": "Calculus & Linear Algebra"}],
            },
            "AIML": {
                "Sem 1": [
                    {"code": "B25MCS101", "name": "Calculus & Linear Algebra"},
                    {"code": "B25CCS102", "name": "Chemistry for Smart Systems"},
                ],
            },
        }
        user = SimpleNamespace(id=1, branch_code="CSE")
        upvote_query = Mock()
        upvote_query.filter.return_value.all.return_value = []

        default_query = self.notes_query([self.note_record()])
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "curriculum_subject_catalog", return_value=catalog),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", default_query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                default_response = self.client.get("/notes")

        self.assertEqual(default_response.status_code, 200)
        default_query.filter.assert_not_called()
        default_query.filter_by.assert_any_call(is_verified=True)
        self.assertIn('value="all" selected', default_response.get_data(as_text=True))

        manual_query = self.notes_query([self.note_record()])
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module, "curriculum_subject_catalog", return_value=catalog),
                patch.object(app_module, "subject_choices_for", return_value=[]),
                patch.object(app_module.Note, "query", manual_query),
                patch.object(app_module.Upvote, "query", upvote_query),
            ):
                manual_response = self.client.get("/notes?branch=AIML")

        self.assertEqual(manual_response.status_code, 200)
        manual_sql = str(
            manual_query.filter.call_args.args[0].compile(
                compile_kwargs={"literal_binds": True}
            )
        )
        self.assertIn("AIML", manual_sql)
        self.assertNotIn("B25MCS101", manual_sql)

    def test_read_link_opens_verified_note_from_another_user(self):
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
                patch.object(app_module, "note_rating_summaries", return_value={}),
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
        self.assertNotIn(b"Copy share link", response.data)
        self.assertNotIn(b"data-copy-page-url", response.data)
        self.assertIn(b"Download file", response.data)
        self.assertIn(b"Summarize", response.data)
        self.assertIn(b"Uploaded", response.data)

    def test_remote_supabase_catalog_note_opens_without_local_row(self):
        record = {
            "note_id": 806,
            "title": "Shared Supabase Notes",
            "storage_path": "notes/" + "d" * 32 + ".pdf",
            "file_name": "shared-notes.pdf",
            "content_type": "application/pdf",
            "uploader_name": "Another Student",
            "uploader_email": "another@example.edu",
            "is_active": True,
        }
        self.catalog_records = [record]
        rating_query = Mock()
        rating_query.filter_by.return_value.first.return_value = None
        scratchpad_query = Mock()
        scratchpad_query.filter_by.return_value.first.return_value = None
        upvote_query = Mock()
        upvote_query.filter_by.return_value.first.return_value = None

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module, "get_current_user", return_value=SimpleNamespace(id=1)),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module.Rating, "query", rating_query),
                patch.object(app_module.PersonalNote, "query", scratchpad_query),
                patch.object(app_module.Upvote, "query", upvote_query),
                patch.object(
                    app_module,
                    "resolve_note_pdf_url",
                    return_value="https://example.test/shared.pdf",
                ),
            ):
                response = self.client.get("/notes/806/view")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Shared Supabase Notes", response.data)
        self.assertIn(b"https://example.test/shared.pdf", response.data)
        self.assertIn(b"/notes/download/806", response.data)

    def test_api_rating_accepts_a_note_found_only_in_the_find_notes_catalog(self):
        self.catalog_records = [{
            "note_id": "807",
            "title": "Shared note",
            "storage_path": "notes/shared-note.pdf",
            "file_name": "shared-note.pdf",
            "content_type": "application/pdf",
            "uploader_email": "uploader@example.com",
            "is_active": True,
        }]
        user = SimpleNamespace(
            id=1,
            auth_user_id="auth-user-1",
            email="student@example.com",
            full_name="Test Student",
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "save_note_rating", return_value={
                    "average_rating": 5.0,
                    "rating_count": 1,
                    "user_rating": 5,
                }) as save_rating,
            ):
                response = self.client.post("/api/notes/807/rate", json={"rating": 5})

        self.assertEqual(response.status_code, 200)
        save_rating.assert_called_once_with(
            807,
            "auth-user-1",
            "student@example.com",
            5,
            review_text="",
            reviewer_name="Test Student",
        )

    def test_legacy_rating_route_accepts_a_supabase_only_note(self):
        self.catalog_records = [{
            "note_id": 808,
            "title": "Shared note",
            "storage_path": "notes/shared-note.pdf",
            "file_name": "shared-note.pdf",
            "content_type": "application/pdf",
            "uploader_email": "uploader@example.com",
            "is_active": True,
        }]
        user = SimpleNamespace(
            id=1,
            auth_user_id="auth-user-1",
            email="student@example.com",
            full_name="Test Student",
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "save_note_rating", return_value={
                    "average_rating": 4.0,
                    "rating_count": 1,
                    "user_rating": 4,
                }) as save_rating,
            ):
                response = self.client.post("/notes/rate/808", json={"score": 4})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["user_score"], 4)
        save_rating.assert_called_once_with(
            808,
            "auth-user-1",
            "student@example.com",
            4,
            reviewer_name="Test Student",
        )

    def test_supabase_rating_api_returns_updated_summary(self):
        note = self.note_record()
        user = SimpleNamespace(
            id=1,
            auth_user_id="auth-user-1",
            email="student@example.com",
        )

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "save_note_rating", return_value={
                    "average_rating": 4.5,
                    "rating_count": 4,
                    "user_rating": 5,
                }) as save_rating,
            ):
                response = self.client.post("/api/notes/42/rate", json={"rating": 5})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "success": True,
            "average_rating": 4.5,
            "rating_count": 4,
            "user_rating": 5,
            "user_score": 5,
            "rating_breakdown": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
        })
        save_rating.assert_called_once_with(
            42,
            "auth-user-1",
            "student@example.com",
            5,
            review_text="",
            reviewer_name="",
        )

    def test_supabase_rating_api_rejects_bad_scores_and_handles_storage_failure(self):
        note = self.note_record()
        user = SimpleNamespace(
            id=1,
            auth_user_id="auth-user-1",
            email="student@example.com",
        )

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=note),
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "save_note_rating") as save_rating,
            ):
                invalid_response = self.client.post(
                    "/api/notes/42/rate",
                    json={"rating": 6},
                )
                save_rating.assert_not_called()
                save_rating.side_effect = RuntimeError("Supabase unavailable")
                failed_response = self.client.post(
                    "/api/notes/42/rate",
                    json={"rating": 4},
                )

        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(failed_response.status_code, 503)

    def test_download_link_serves_verified_note_from_another_user(self):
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

    def test_remote_supabase_catalog_note_can_be_downloaded_without_local_row(self):
        record = {
            "note_id": 805,
            "title": "Shared Supabase Notes",
            "storage_path": "notes/" + "c" * 32 + ".pdf",
            "file_name": "shared-notes.pdf",
            "content_type": "application/pdf",
            "uploader_name": "Another Student",
            "uploader_email": "another@example.edu",
            "is_active": True,
        }
        self.catalog_records = [record]

        with app_module.app.app_context():
            with (
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module, "get_current_user", return_value=SimpleNamespace(id=1)),
                patch.object(app_module, "download_pdf", return_value=b"%PDF-remote"),
            ):
                response = self.client.get("/notes/download/805")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"%PDF-remote")
        self.assertIn("attachment; filename=shared-notes.pdf", response.headers["Content-Disposition"])
