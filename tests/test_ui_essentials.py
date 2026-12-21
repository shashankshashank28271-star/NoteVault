import unittest

import app as app_module


class UiEssentialsTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_shared_shell_includes_accessibility_and_navigation_controls(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('<a href="#main-content" class="skip-to-content">Skip to content</a>', html)
        self.assertIn('id="main-content"', html)
        self.assertIn('id="mobileMenuToggle"', html)
        self.assertIn('id="mobileMenuDrawer"', html)
        self.assertIn('id="backToTop"', html)
        self.assertIn('id="confirmActionDialog"', html)
        self.assertIn('id="workspaceSidebar"', html)
        self.assertEqual(html.count('data-sidebar-toggle'), 2)
        self.assertIn('"notevault_sidebar_collapsed"', html)
        self.assertIn("sidebar.js?v=1", html)
        self.assertIn('data-toast-region', html)
        self.assertIn('dataset.theme = preference === "dark" ? "dark" : "light"', html)
        self.assertIn('"notevault-theme"', html)
        self.assertIn('rel="icon" type="image/png"', html)
        self.assertIn('rel="apple-touch-icon"', html)
        self.assertIn('class="brand-logo-img" width="32" height="32"', html)
        self.assertIn("theme.css?v=56", html)
        self.assertIn("microinteractions.css?v=6", html)
        sidebar_script = self.client.get("/static/js/sidebar.js?v=1")
        self.assertEqual(sidebar_script.status_code, 200)
        logo = self.client.get("/static/img/notevault-logo.png")
        self.assertEqual(logo.status_code, 200)
        self.assertEqual(logo.mimetype, "image/png")
        manifest = self.client.get("/manifest.json")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(
            manifest.get_json()["icons"][0]["src"],
            "/static/img/notevault-logo.png",
        )

    def test_mobile_navigation_uses_notes_route_and_center_upload_action(self):
        response = self.client.get("/")
        css_response = self.client.get("/static/css/theme.css?v=56")
        micro_css_response = self.client.get("/static/css/microinteractions.css?v=6")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(css_response.status_code, 200)
        self.assertEqual(micro_css_response.status_code, 200)
        self.assertIn("max-age=86400", css_response.headers["Cache-Control"])
        html = response.get_data(as_text=True)
        styles = css_response.get_data(as_text=True)
        micro_styles = micro_css_response.get_data(as_text=True)
        self.assertIn('href="/notes"', html)
        self.assertIn("data-nav-upload", html)
        self.assertIn('aria-label="Main navigation"', html)
        self.assertIn("@media (min-width: 769px)", styles)
        self.assertIn("@media (max-width: 768px)", styles)
        self.assertIn("padding-bottom: calc(72px + env(safe-area-inset-bottom))", styles)
        self.assertIn("bottom: calc(72px + env(safe-area-inset-bottom) + 14px)", styles)
        self.assertIn("--brand-primary: #173B73", styles)
        self.assertIn("--gold-primary: #C9972C", styles)
        self.assertIn('html[data-sidebar-collapsed="true"]', styles)
        self.assertIn("transition: width 220ms ease", styles)
        self.assertIn("@media (max-width: 768px)", styles)
        self.assertIn("--bg-page: #0A1628", styles)
        self.assertIn("grid-template-areas:", styles)
        self.assertIn("@media (max-width: 320px)", styles)
        self.assertIn("gap: 10px", styles)
        self.assertIn("width: 38px", micro_styles)
        self.assertIn("height: 38px", micro_styles)
        self.assertIn("inset: 56px 0 0 auto", micro_styles)
        self.assertIn("grid-template-columns: minmax(0, 1fr) 60px", styles)

    def test_registration_password_fields_have_visibility_controls(self):
        response = self.client.get("/signup")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertEqual(html.count('class="password-visibility-toggle"'), 2)
        self.assertIn('aria-label="Show password"', html)
        self.assertIn("js/auth.js", html)

    def test_ui_keeps_filter_only_browsing_and_omits_prohibited_prompts(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for home_feature in (
            "Study Smarter.",
            "Share Faster.",
            "Verified Notes",
            "Flashcards",
            "Mind Maps",
            "AI-Ready Notes",
            "RRCE Trusted",
            "home-ai-showcase",
        ):
            self.assertIn(home_feature, html)
        self.assertIn("Summary", html)
        for filter_id in (
            "homeBranchFilter",
            "homeSemesterFilter",
            "homeSubjectFilter",
            "homeNoteTypeFilter",
        ):
            self.assertIn(f'id="{filter_id}"', html)
        self.assertNotIn('type="search"', html)
        self.assertNotIn('name="q"', html)
        self.assertNotIn("Cookie preferences", html)
        self.assertNotIn("Frequently asked questions", html)


if __name__ == "__main__":
    unittest.main()
