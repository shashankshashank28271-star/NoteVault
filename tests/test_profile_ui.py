import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class ProfileUiTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "ada@example.com",
                    "local_user_id": 42,
                    "full_name": "Ada Lovelace",
                    "branch": "CV",
                    "semester": 5,
                    "section": "A",
                    "logged_in": True,
                    "avatar_url": "https://example.test/ada.png",
                }
            )
        self.user = SimpleNamespace(
            id=42,
            full_name="Ada Lovelace",
            email="ada@example.com",
            branch_code="CV",
            semester=5,
            role="student",
            academic_year=None,
        )

    def test_profile_renders_real_activity_and_existing_avatar_controls(self):
        note = SimpleNamespace(
            id=17,
            title="Linear Algebra Notes",
            branch="CV",
            semester="Sem 5",
            module_number="Module 2",
            uploader_role="student",
            average_rating=4.5,
            rating_count=2,
            page_count=24,
        )
        query = Mock()
        query.filter_by.return_value.order_by.return_value.all.return_value = [note]

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module.Note, "query", query),
            ):
                response = self.client.get("/profile")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Ada Lovelace", html)
        self.assertIn("https://example.test/ada.png", html)
        self.assertIn(">A</strong>", html)
        self.assertIn("Total Notes Uploaded", html)
        self.assertIn('data-profile-counter="1"', html)
        self.assertIn('data-profile-counter="24"', html)
        self.assertIn("Linear Algebra Notes", html)
        self.assertIn('id="avatarChangeButton"', html)
        self.assertIn('aria-label="Edit profile picture"', html)
        self.assertIn('data-avatar-action="edit"', html)
        self.assertIn("Edit / Resize Current Photo", html)
        self.assertIn("Upload New Photo", html)
        self.assertIn('id="avatarFileInput"', html)
        self.assertIn('id="avatarCropModal"', html)
        self.assertIn('id="avatarCropPreview"', html)
        self.assertIn('width="512" height="512"', html)
        self.assertIn('min="1" max="3" step="0.05" value="1"', html)
        self.assertIn('id="avatarCropZoomValue" aria-live="polite"', html)
        self.assertIn('class="avatar-crop-actions avatar-crop-actions-footer"', html)
        self.assertIn('id="avatarCropRotate"', html)
        self.assertIn('id="avatarCropChangePhoto"', html)
        self.assertIn("Save &amp; Upload", html)
        self.assertIn("profile.js", html)
        self.assertIn("profile_avatar.js", html)
        self.assertIn("profile_avatar.js?v=avatar-crop-v4", html)
        self.assertIn('href="/settings"', html)
        self.assertIn("Account Settings", html)
        self.assertIn('id="profileAcademicYear"', html)

    def test_profile_with_existing_year_keeps_empty_state_and_hides_year_update(self):
        self.user.academic_year = "2024-2025"
        query = Mock()
        query.filter_by.return_value.order_by.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(app_module, "note_rating_summaries", return_value={}),
                patch.object(app_module.Note, "query", query),
            ):
                response = self.client.get("/profile")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("You haven't uploaded any notes yet", html)
        self.assertIn("2024-2025", html)
        self.assertNotIn('id="profileAcademicYear"', html)
        self.assertNotIn('href="#profileEditSection"', html)

    def test_web_manifest_uses_the_blue_brand_color(self):
        response = self.client.get("/manifest.json")

        self.assertEqual(response.status_code, 200)
        manifest = json.loads(response.get_data(as_text=True))
        self.assertEqual(manifest["theme_color"], "#102B50")


if __name__ == "__main__":
    unittest.main()
