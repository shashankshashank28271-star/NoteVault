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
            'data-note-branch=""',
            'data-note-semester=""',
            'id="noteAiSummaryPanel"',
            'id="noteAiSummaryText"',
            "<h3>Flashcards</h3>",
            "Download Flashcards",
            "Shuffle",
            'id="noteAiShuffleCards"',
            'id="noteAiMindMap"',
            "Download Mind Map",
            "Print Mind Map",
            "Flashcards",
            "Mind Map",
            "Summary",
            "Four ways to make an idea stick.",
            "js/note_ai.js?v=11",
        ):
            self.assertIn(expected, html)
        self.assertNotIn("A4 Mind Map", html)
        self.assertNotIn("3D Flashcards", html)
        self.assertNotIn("noteAiPreviousCard", html)
        self.assertNotIn("noteAiNextCard", html)
        self.assertNotIn("Card 0 of 0", html)

    def test_flashcard_script_renders_independent_cards_in_a_list(self):
        response = self.client.get("/static/js/note_ai.js")

        self.assertEqual(response.status_code, 200)
        source = response.get_data(as_text=True)
        self.assertIn("flashcardDeck.forEach((card, cardIndex)", source)
        self.assertIn('flipCard.setAttribute("aria-pressed", "false")', source)
        self.assertIn('flipCard.classList.toggle("is-flipped", flipped)', source)
        self.assertNotIn("activeCardIndex", source)
        self.assertNotIn("noteAiPreviousCard", source)
        self.assertNotIn("noteAiNextCard", source)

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
        self.assertIn(r'if (!/^[1-9]\d*$/.test(activeNoteId))', source)
        self.assertIn("note_context: context", source)
        for field in ("note_id", "title", "subject", "module", "branch", "semester"):
            self.assertIn(f"{field}: ", source)
        self.assertIn("trigger.dataset.noteBranch", source)
        self.assertIn("trigger.dataset.noteSemester", source)
        chat_flow = source[source.index("chatForm.addEventListener"):]
        self.assertIn("finally {", chat_flow)
        self.assertIn('status.textContent = "";', chat_flow)
        self.assertIn("body.is-ai-loading .page-progress", styles)
        self.assertIn("rotateY(180deg)", styles)
        self.assertIn("overscroll-behavior: contain", styles)
        self.assertIn("scroll-behavior: smooth", styles)
        self.assertIn("position: sticky", styles)
        self.assertIn("grid-template-columns: minmax(0, 1fr)", styles)
