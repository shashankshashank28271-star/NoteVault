import unittest

import app as app_module


class AIStudyToolsUITests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_global_study_tools_dialog_includes_all_tools_and_controls(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for expected in (
            'id="noteAiDialog"',
            'class="note-ai-tool-nav"',
            'data-ai-action="summary"',
            'data-ai-action="flashcards"',
            'data-ai-action="ask"',
            'data-ai-action="mind-map"',
            'id="noteAiSummaryPanel"',
            'id="noteAiSummaryText"',
            "Previous",
            "Next",
            "Shuffle",
            "Card 0 of 0",
            'id="noteAiMindMap"',
            "Download Mind Map",
            "Print Mind Map",
            "3D Flashcards",
            "Mind Map",
            "Summary",
            "Four ways to make an idea stick.",
            "js/note_ai.js?v=8",
        ):
            self.assertIn(expected, html)
        self.assertNotIn("A4 Mind Map", html)

    def test_study_tools_use_relative_api_paths_and_lock_page_scroll(self):
        response = self.client.get("/static/js/note_ai.js")
        css_response = self.client.get("/static/css/theme.css")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(css_response.status_code, 200)
        source = response.get_data(as_text=True)
        styles = css_response.get_data(as_text=True)
        response.close()
        css_response.close()
        self.assertNotIn("127.0.0.1", source)
        self.assertNotIn("localhost", source)
        self.assertIn("study-drawer-open", source)
        self.assertIn("`/api/notes/${encodeURIComponent(activeNoteId)}", source)
        self.assertIn("].some((element) => !element)) return;", source)
        self.assertIn('classList.add("is-ai-loading")', source)
        self.assertIn('summary: "summary"', source)
        self.assertIn("body.is-ai-loading .page-progress", styles)
        self.assertIn("rotateY(180deg)", styles)
        self.assertIn("overscroll-behavior: contain", styles)
