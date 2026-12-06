import io
import unittest
import uuid
from unittest.mock import patch

from app import app, db
from models import CommunityPost, CommunityReply, User
from services.moderation_service import validate_community_content
from werkzeug.security import generate_password_hash


class CommunityTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.email = f"community-{uuid.uuid4().hex}@rrce.edu"
        with app.app_context():
            self.user = User(
                full_name="Community Test",
                email=self.email,
                password_hash=generate_password_hash("CommunityPass123!"),
                branch_code="CSE",
                semester=1,
                academic_year="2nd Year",
            )
            db.session.add(self.user)
            db.session.commit()
            self.user_id = self.user.id
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.user_id
            browser_session["email"] = self.email

    def tearDown(self):
        with app.app_context():
            for post in CommunityPost.query.filter_by(user_id=self.user_id).all():
                db.session.delete(post)
            User.query.filter_by(id=self.user_id).delete()
            db.session.commit()

    def test_feed_shows_branch_channels_and_identity(self):
        with app.app_context():
            db.session.add(CommunityPost(
                user_id=self.user_id,
                branch_code="CSE",
                content="Calculus study group this afternoon.",
            ))
            db.session.commit()

        response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"All Branches", response.data)
        self.assertIn(b"Civil", response.data)
        self.assertIn(b"Start a conversation", response.data)
        self.assertIn(b"Community Test", response.data)
        self.assertIn(b"\xe2\x80\xa2 2nd Year", response.data)
        self.assertIn(b"CSE", response.data)

    def test_moderation_catches_links_phone_numbers_and_obfuscation(self):
        for content in (
            "Visit https://example.dev",
            "Call me at 123-456-7890",
            "That is f.u.c.k",
            "This is looooooooong spam",
        ):
            with self.subTest(content=content):
                self.assertIsNotNone(validate_community_content(content))

    def test_moderation_rejects_profanity_before_post_is_saved(self):
        response = self.client.post(
            "/community/posts",
            data={"content": "This is shit.", "branch_code": "CSE"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_data(as_text=True),
            "Post blocked: please keep discussions respectful, academic, and free of "
            "restricted words or spam links",
        )
        with app.app_context():
            self.assertEqual(CommunityPost.query.filter_by(user_id=self.user_id).count(), 0)

    def test_post_rate_limit_and_reply_moderation(self):
        created = self.client.post(
            "/community/posts",
            data={"content": "Can someone share calculus study tips?", "branch_code": "CSE"},
        )
        self.assertEqual(created.status_code, 302)
        with app.app_context():
            post = CommunityPost.query.filter_by(user_id=self.user_id).one()
            post_id = post.id

        too_soon = self.client.post(
            "/community/posts",
            data={"content": "Another academic question", "branch_code": "CSE"},
        )
        self.assertEqual(too_soon.status_code, 400)
        self.assertIn("wait 15 seconds", too_soon.get_data(as_text=True))

        blocked_reply = self.client.post(
            f"/community/posts/{post_id}/replies",
            data={"content": "www.example.com"},
        )
        self.assertEqual(blocked_reply.status_code, 400)
        accepted_reply = self.client.post(
            f"/community/posts/{post_id}/replies",
            data={"content": "Could you share the module name?"},
        )
        self.assertEqual(accepted_reply.status_code, 302)
        with app.app_context():
            self.assertEqual(CommunityReply.query.filter_by(post_id=post_id).count(), 1)

    def test_post_image_is_validated_and_uploaded_to_storage(self):
        with patch("app.upload_community_image", return_value="community/test.png") as upload:
            response = self.client.post(
                "/community/posts",
                data={
                    "content": "Sharing my lecture diagram.",
                    "branch_code": "CSE",
                    "image": (io.BytesIO(b"\x89PNG\r\n\x1a\nimage-data"), "diagram.png"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 302)
        upload.assert_called_once()
        with app.app_context():
            post = CommunityPost.query.filter_by(user_id=self.user_id).one()
            self.assertEqual(post.image_path, "community/test.png")

    def test_profile_saves_academic_year_only_once(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.user_id
            browser_session["email"] = self.email
        with app.app_context():
            user = db.session.get(User, self.user_id)
            user.academic_year = None
            db.session.commit()

        saved = self.client.post("/profile", data={"academic_year": "3rd Year"})
        self.assertEqual(saved.status_code, 302)
        changed = self.client.post("/profile", data={"academic_year": "4th Year"})
        self.assertEqual(changed.status_code, 302)
        with app.app_context():
            self.assertEqual(db.session.get(User, self.user_id).academic_year, "3rd Year")


if __name__ == "__main__":
    unittest.main()
