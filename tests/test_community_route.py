import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module


class CommunityRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        configured = patch.object(
            app_module, "is_community_feed_configured", return_value=False
        )
        configured.start()
        self.addCleanup(configured.stop)
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": "supabase-user",
                    "email": "student@example.com",
                    "local_user_id": 1,
                    "full_name": "Test Student",
                    "branch": "CV",
                    "semester": 1,
                    "logged_in": True,
                }
            )

    @staticmethod
    def posts_query(posts=None, error=None):
        query = Mock()
        query.filter_by.return_value = query
        query.options.return_value = query
        query.order_by.return_value = query
        query.limit.return_value = query
        if error:
            query.all.side_effect = error
        else:
            query.all.return_value = posts or []
        return query

    def test_missing_community_column_renders_empty_feed(self):
        query = self.posts_query(error=RuntimeError("column does not exist"))
        with app_module.app.app_context():
            with patch.object(app_module.CommunityPost, "query", query):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Nothing here yet", response.data)
        self.assertIn(b"Learn Together.", response.data)

    def test_composer_keeps_post_and_image_upload_fields(self):
        user = SimpleNamespace(id=1, branch_code="CV")
        posts_query = self.posts_query()
        likes_query = Mock()
        likes_query.join.return_value.filter.return_value.all.return_value = []
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module.CommunityPost, "query", posts_query),
                patch.object(app_module.CommunityLike, "query", likes_query),
            ):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'action="/community/posts"', response.data)
        self.assertIn(
            b'placeholder="Ask a doubt, share notes, or post an exam tip..."',
            response.data,
        )
        self.assertIn(b'name="image"', response.data)
        self.assertIn(b'href="/community?tab=latest"', response.data)

    def test_post_without_id_is_skipped(self):
        post = SimpleNamespace(user_id=2, content="Malformed post")
        query = self.posts_query(posts=[post])
        with app_module.app.app_context():
            with patch.object(app_module.CommunityPost, "query", query):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Nothing here yet", response.data)
        self.assertNotIn(b"Malformed post", response.data)

    def test_post_with_missing_optional_fields_renders(self):
        post = SimpleNamespace(
            id=3,
            user_id=2,
            content="A community post",
            author=None,
            created_at=None,
            replies=[SimpleNamespace(content="A reply", author=None, created_at=None)],
        )
        posts_query = self.posts_query(posts=[post])
        likes_query = Mock()
        likes_query.join.return_value.filter.return_value.all.return_value = []
        with app_module.app.app_context():
            with (
                patch.object(app_module.CommunityPost, "query", posts_query),
                patch.object(app_module.CommunityLike, "query", likes_query),
            ):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"A community post", response.data)
        self.assertIn(b"A reply", response.data)
        self.assertIn(b"Community member", response.data)
        self.assertIn(b"data-community-post-card", response.data)
        self.assertNotIn(b'type="search"', response.data)
        self.assertNotIn(b"data-community-filter", response.data)
        self.assertIn(b"Reply", response.data)
        self.assertIn(b"Like", response.data)

    def test_user_sees_another_branches_post_newest_first(self):
        user_b = SimpleNamespace(id=2, branch_code="CSE")
        post_by_user_a = SimpleNamespace(
            id=9,
            user_id=1,
            branch_code="CV",
            content="A post from another branch",
            image_path=None,
            image_url=None,
            author=SimpleNamespace(full_name="User A", semester=4),
            created_at=None,
            replies=[],
            likes=[],
        )
        posts_query = self.posts_query(posts=[post_by_user_a])
        likes_query = Mock()
        likes_query.join.return_value.filter.return_value.all.return_value = []

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user_b),
                patch.object(app_module.CommunityPost, "query", posts_query),
                patch.object(app_module.CommunityLike, "query", likes_query),
            ):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"A post from another branch", response.data)
        self.assertIn(b"User A", response.data)
        self.assertIn(b"@cv", response.data)
        posts_query.filter_by.assert_not_called()
        posts_query.order_by.assert_called_once()
        self.assertIn("created_at DESC", str(posts_query.order_by.call_args.args[0]))
        rendered_like_filter = str(likes_query.join.return_value.filter.call_args.args)
        self.assertNotIn("branch_code", rendered_like_filter)

    def test_user_without_a_branch_can_read_the_community_feed(self):
        user_b = SimpleNamespace(id=2, branch_code=None)
        post_by_user_a = SimpleNamespace(
            id=10,
            user_id=1,
            branch_code="CV",
            content="Readable without a selected branch",
            image_path=None,
            image_url=None,
            author=SimpleNamespace(full_name="User A", semester=4),
            created_at=None,
            replies=[],
            likes=[],
        )
        posts_query = self.posts_query(posts=[post_by_user_a])
        likes_query = Mock()
        likes_query.join.return_value.filter.return_value.all.return_value = []
        with self.client.session_transaction() as browser_session:
            browser_session.pop("branch", None)

        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user_b),
                patch.object(app_module.CommunityPost, "query", posts_query),
                patch.object(app_module.CommunityLike, "query", likes_query),
            ):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Readable without a selected branch", response.data)
        self.assertIn(b"Finish onboarding", response.data)
        self.assertNotIn(b'class="community-composer"', response.data)

    def test_home_and_latest_render_shared_posts_and_replies(self):
        remote_post = SimpleNamespace(
            id="post-remote-1",
            feed_id="supabase-post-remote-1",
            is_remote_community_post=True,
            user_id=None,
            branch_code="CSE",
            content="Shared post from another user",
            image_path="community/shared.png",
            image_url=None,
            created_at=None,
            author=SimpleNamespace(
                auth_user_id=None,
                full_name="Shared Author",
                semester="4",
                is_verified=False,
            ),
            replies=[
                SimpleNamespace(
                    content="Shared reply",
                    created_at=None,
                    author=SimpleNamespace(
                        full_name="Reply Author",
                        semester="2",
                        is_verified=False,
                    ),
                )
            ],
            likes=[],
        )
        remote_post_other_branch = SimpleNamespace(
            id="post-remote-2",
            feed_id="supabase-post-remote-2",
            is_remote_community_post=True,
            user_id=None,
            branch_code="ECE",
            content="Shared post from a different branch",
            image_path=None,
            image_url=None,
            created_at=None,
            author=SimpleNamespace(
                auth_user_id=None,
                full_name="Another Shared Author",
                semester="2",
                is_verified=False,
            ),
            replies=[],
            likes=[],
        )
        empty_local_query = self.posts_query()
        for tab in ("home", "latest"):
            with self.subTest(tab=tab), app_module.app.app_context():
                with (
                    patch.object(
                        app_module,
                        "get_current_user",
                        return_value=SimpleNamespace(id=2, branch_code="ECE"),
                    ),
                    patch.object(
                        app_module.CommunityPost, "query", empty_local_query
                    ),
                    patch.object(
                        app_module,
                        "is_community_feed_configured",
                        return_value=True,
                    ),
                    patch.object(
                        app_module,
                        "list_community_posts",
                        return_value=[remote_post, remote_post_other_branch],
                    ),
                    patch.object(
                        app_module,
                        "create_community_image_url",
                        return_value="https://example.test/shared.png",
                    ),
                ):
                    response = self.client.get(
                        "/community" if tab == "home" else "/community?tab=latest"
                    )

            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Shared post from another user", response.data)
            self.assertIn(b"Shared Author", response.data)
            self.assertIn(b"@cse", response.data)
            self.assertIn(b"Sem 4", response.data)
            self.assertIn(b"Shared reply", response.data)
            self.assertIn(b"Reply Author", response.data)
            self.assertIn(b"https://example.test/shared.png", response.data)
            self.assertIn(b"Shared post from a different branch", response.data)
            self.assertIn(b"Another Shared Author", response.data)

    def test_vercel_reads_supabase_even_when_feed_config_check_is_false(self):
        remote_post = SimpleNamespace(
            id="vercel-post",
            feed_id="supabase-vercel-post",
            is_remote_community_post=True,
            user_id=None,
            branch_code="CSE",
            content="Loaded directly from Supabase on Vercel",
            image_path=None,
            image_url=None,
            created_at=None,
            author=SimpleNamespace(
                auth_user_id=None,
                full_name="Shared Author",
                semester="3",
                is_verified=False,
            ),
            replies=[],
            likes=[],
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module, "IS_VERCEL", True),
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=2, branch_code="ECE"),
                ),
                patch.object(app_module.CommunityPost, "query", self.posts_query()),
                patch.object(app_module, "list_community_posts", return_value=[remote_post]) as read_supabase,
                patch.object(app_module, "get_verified_profiles", return_value={}),
            ):
                response = self.client.get("/community?tab=latest")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Loaded directly from Supabase on Vercel", response.data)
        read_supabase.assert_called_once_with()

    def test_shared_feed_error_is_logged_and_renders_styled_page(self):
        error = RuntimeError("permission denied for table community_posts")
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=2, branch_code="ECE"),
                ),
                patch.object(app_module.CommunityPost, "query", self.posts_query()),
                patch.object(
                    app_module,
                    "is_community_feed_configured",
                    return_value=True,
                ),
                patch.object(app_module, "list_community_posts", side_effect=error),
                patch.object(app_module, "get_verified_profiles", return_value={}),
            ):
                with self.assertLogs(app_module.app.logger, level="ERROR") as logs:
                    response = self.client.get("/community")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b'class="community-empty-state" role="alert"', response.data)
        self.assertIn(b"Community posts are temporarily unavailable", response.data)
        self.assertNotIn(b"permission denied for table", response.data)
        self.assertIn(repr(error), "\n".join(logs.output))

    def test_post_image_error_is_logged_without_hiding_the_feed(self):
        remote_post = SimpleNamespace(
            id="remote-image-error",
            feed_id="supabase-remote-image-error",
            is_remote_community_post=True,
            user_id=None,
            branch_code="CSE",
            content="Post remains visible when its image fails",
            image_path="community/missing.png",
            image_url=None,
            created_at=None,
            author=SimpleNamespace(
                auth_user_id=None,
                full_name="Shared Author",
                semester="4",
                is_verified=False,
            ),
            replies=[],
            likes=[],
        )
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_current_user",
                    return_value=SimpleNamespace(id=2, branch_code="ECE"),
                ),
                patch.object(app_module.CommunityPost, "query", self.posts_query()),
                patch.object(app_module, "is_community_feed_configured", return_value=True),
                patch.object(app_module, "list_community_posts", return_value=[remote_post]),
                patch.object(app_module, "get_verified_profiles", return_value={}),
                patch.object(
                    app_module,
                    "create_community_image_url",
                    side_effect=RuntimeError("storage unavailable"),
                ),
                self.assertLogs(app_module.app.logger, level="ERROR") as logs,
            ):
                response = self.client.get("/community")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Post remains visible when its image fails", response.data)
        self.assertIn("storage unavailable", "\n".join(logs.output))

    def test_create_post_keeps_the_existing_posting_action(self):
        user = SimpleNamespace(id=1, branch_code="CV")
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "community_rate_limit_response", return_value=None),
                patch.object(app_module, "validate_community_content", return_value=None),
                patch.object(app_module, "CommunityPost") as post_model,
                patch.object(app_module, "log_user_activity") as log_activity,
                patch.object(app_module.db.session, "add") as add,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/community/posts",
                    data={"content": "Sharing my lecture notes"},
                )

        self.assertEqual(response.status_code, 302)
        post_model.assert_called_once_with(
            user_id=1,
            branch_code="CV",
            content="Sharing my lecture notes",
            image_path=None,
        )
        add.assert_called_once_with(post_model.return_value)
        commit.assert_called_once()
        log_activity.assert_called_once_with(
            user,
            "community_post",
            "Sharing my lecture notes",
        )

    def test_configured_create_post_inserts_into_shared_supabase_feed(self):
        user = SimpleNamespace(
            id=1,
            branch_code="CV",
            full_name="Test Student",
            email="student@example.com",
            academic_year="1st Year",
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "community_rate_limit_response", return_value=None),
                patch.object(app_module, "validate_community_content", return_value=None),
                patch.object(app_module, "is_community_feed_configured", return_value=True),
                patch.object(app_module, "insert_shared_community_post") as insert_post,
                patch.object(app_module, "log_user_activity") as log_activity,
                patch.object(app_module.db.session, "add") as add,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/community/posts",
                    data={"content": "Sharing my lecture notes"},
                )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/community")
        payload = insert_post.call_args.kwargs
        self.assertEqual(
            {key: value for key, value in payload.items() if key != "created_at"},
            {
                "branch": "CV",
                "author_name": "Test Student",
                "author_email": "student@example.com",
                "academic_year": "1st Year",
                "content": "Sharing my lecture notes",
                "image_url": None,
            },
        )
        self.assertTrue(payload["created_at"])
        add.assert_not_called()
        commit.assert_not_called()
        log_activity.assert_called_once_with(
            user,
            "community_post",
            "Sharing my lecture notes",
        )

    def test_like_action_returns_updated_reaction_state(self):
        user = SimpleNamespace(id=1, branch_code="CV")
        post = SimpleNamespace(id=3)
        post_query = Mock()
        post_query.filter_by.return_value.first.return_value = post
        likes_query = Mock()
        likes_query.filter_by.return_value.first.return_value = None
        likes_query.filter_by.return_value.count.return_value = 4
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=user),
                patch.object(app_module, "community_rate_limit_response", return_value=None),
                patch.object(app_module.CommunityPost, "query", post_query),
                patch.object(app_module.CommunityLike, "query", likes_query),
                patch.object(app_module.db.session, "add") as add,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = self.client.post(
                    "/community/posts/3/like",
                    headers={"Accept": "application/json"},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"liked": True, "count": 4})
        add.assert_called_once()
        commit.assert_called_once()
