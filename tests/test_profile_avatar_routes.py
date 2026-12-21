import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class ProfileAvatarRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "local_user_id": 1,
                    "logged_in": True,
                }
            )
        self.user = SimpleNamespace(
            auth_user_id="12345678-1234-1234-1234-123456789012",
            email="student@example.com",
        )

    def post_avatar(self):
        return self.client.post(
            "/profile/avatar",
            data={
                "avatar": (
                    io.BytesIO(b"\xff\xd8\xffcompressed-jpeg"),
                    "avatar.jpg",
                    "image/jpeg",
                )
            },
            content_type="multipart/form-data",
        )

    def test_jpeg_upload_uses_storage_and_updates_profile(self):
        avatar_url = "https://example.test/avatars/avatar.jpg"
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(
                    app_module,
                    "get_user_profile",
                    return_value={"user_id": self.user.auth_user_id},
                ),
                patch.object(
                    app_module,
                    "upload_avatar",
                    return_value=avatar_url,
                ) as upload,
                patch.object(app_module, "update_user_avatar") as update,
            ):
                response = self.post_avatar()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True, "avatar_url": avatar_url})
        upload.assert_called_once_with(
            self.user.auth_user_id,
            "avatar.jpg",
            b"\xff\xd8\xffcompressed-jpeg",
            "image/jpeg",
        )
        update.assert_called_once_with(self.user.auth_user_id, avatar_url)

    def test_storage_errors_return_actionable_json(self):
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(
                    app_module,
                    "get_user_profile",
                    return_value={"user_id": self.user.auth_user_id},
                ),
                patch.object(
                    app_module,
                    "upload_avatar",
                    side_effect=RuntimeError("Storage bucket permission denied"),
                ),
            ):
                response = self.post_avatar()

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.get_json()["error"],
            "Could not save your profile picture. Please try again. "
            "Server detail: Storage bucket permission denied",
        )


if __name__ == "__main__":
    unittest.main()
