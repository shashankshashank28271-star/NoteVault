import io
import unittest
import uuid
from unittest.mock import Mock, patch

from app import app, db
from models import CommunityLike, CommunityPost, CommunityReply, User
from services.moderation_service import MAX_CONTENT_LENGTH, validate_community_content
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

    def test_feed_is_locked_to_profile_branch_and_shows_identity(self):
        with app.app_context():
            db.session.add(CommunityPost(
                user_id=self.user_id,
                branch_code="CSE",
                content="Calculus study group in my branch.",
            ))
            db.session.add(CommunityPost(
                user_id=self.user_id,
                branch_code="ECE",
                content="This post belongs to another branch.",
            ))
            db.session.commit()

        response = self.client.get("/community?branch=ECE")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CSE Community", response.data)
        self.assertIn(b"Locked to your onboarding branch", response.data)
        self.assertIn(b"Home", response.data)
        self.assertIn(b"Latest", response.data)
        self.assertIn(b"Community Test", response.data)
        self.assertIn(b"Sem 1", response.data)
        self.assertIn(b"Calculus study group in my branch.", response.data)
        self.assertNotIn(b"All Branches", response.data)
        self.assertNotIn(b"This post belongs to another branch.", response.data)

    def test_post_branch_is_taken_from_authenticated_profile(self):
        with self.client.session_transaction() as browser_session:
            browser_session["branch"] = "ECE"

        response = self.client.post(
            "/community/posts",
            data={
                "content": "Sharing a useful study tip with my classmates.",
                "branch_code": "ECE",
            },
        )

        self.assertEqual(response.status_code, 302)
        with app.app_context():
            post = CommunityPost.query.filter_by(user_id=self.user_id).one()
            self.assertEqual(post.branch_code, "CSE")

    def test_cross_branch_replies_likes_and_deletes_are_rejected(self):
        with app.app_context():
            post = CommunityPost(
                user_id=self.user_id,
                branch_code="ECE",
                content="A post from another branch.",
            )
            db.session.add(post)
            db.session.commit()
            post_id = post.id

        reply_response = self.client.post(
            f"/community/posts/{post_id}/replies",
            data={"content": "I cannot reply across branches."},
        )
        like_response = self.client.post(
            f"/community/posts/{post_id}/like",
            headers={"Accept": "application/json"},
        )
        delete_response = self.client.post(
            f"/community/posts/{post_id}/delete",
        )

        self.assertEqual(reply_response.status_code, 404)
        self.assertEqual(like_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        with app.app_context():
            self.assertEqual(CommunityReply.query.filter_by(post_id=post_id).count(), 0)
            self.assertEqual(CommunityLike.query.filter_by(post_id=post_id).count(), 0)
            self.assertIsNotNone(db.session.get(CommunityPost, post_id))

    def test_like_toggle_returns_live_count_for_branch_post(self):
        with app.app_context():
            post = CommunityPost(
                user_id=self.user_id,
                branch_code="CSE",
                content="A same-branch post to react to.",
            )
            db.session.add(post)
            db.session.commit()
            post_id = post.id

        headers = {"Accept": "application/json"}
        liked = self.client.post(
            f"/community/posts/{post_id}/like",
            headers=headers,
        )
        unliked = self.client.post(
            f"/community/posts/{post_id}/like",
            headers=headers,
        )

        self.assertEqual(liked.status_code, 200)
        self.assertEqual(liked.get_json(), {"liked": True, "count": 1})
        self.assertEqual(unliked.status_code, 200)
        self.assertEqual(unliked.get_json(), {"liked": False, "count": 0})

    def test_community_redirects_to_onboarding_without_a_valid_branch(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            user.branch_code = None
            db.session.commit()

        response = self.client.get("/community")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/onboarding", response.headers["Location"])

    def test_community_uses_authenticated_session_branch_as_fallback(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            user.branch_code = None
            db.session.commit()
        with self.client.session_transaction() as browser_session:
            browser_session["branch"] = "CSE"

        response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CSE Community", response.data)

    def test_community_renders_empty_feed_when_post_query_fails(self):
        post_query = Mock()
        post_query.filter_by.side_effect = RuntimeError(
            "Community database unavailable"
        )

        with app.app_context(), patch.object(CommunityPost, "query", new=post_query):
            with self.assertLogs("app", level="ERROR"):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CSE Community", response.data)

    def test_content_limit_matches_280_character_composer(self):
        self.assertEqual(MAX_CONTENT_LENGTH, 280)
        self.assertIsNone(validate_community_content("word " * 56))
        self.assertIsNotNone(validate_community_content(("word " * 56) + " x"))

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

    def test_hourly_post_limit_blocks_publication(self):
        with patch("app.consume_rate_limit", side_effect=[None, 3600]) as limiter:
            response = self.client.post(
                "/community/posts",
                data={"content": "Could someone share exam tips?"},
            )

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "3600")
        self.assertEqual(
            limiter.call_args_list[1].args,
            ("community-publish", self.user_id, 15, 3600),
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
