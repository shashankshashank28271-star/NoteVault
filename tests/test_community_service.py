import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services import community_service


class FakeSupabaseQuery:
    def __init__(self, client, table_name):
        self.client = client
        self.table_name = table_name
        self.offset = 0
        self.limit = community_service.PAGE_SIZE
        self.inserted_row = None

    def select(self, columns):
        self.client.selections.append((self.table_name, columns))
        return self

    def order(self, column, desc=False):
        self.client.orders.append((self.table_name, column, desc))
        return self

    def range(self, start, end):
        self.offset = start
        self.limit = end - start + 1
        return self

    def insert(self, row):
        self.inserted_row = row
        return self

    def execute(self):
        if self.inserted_row is not None:
            self.client.insertions.append((self.table_name, self.inserted_row))
            return SimpleNamespace(data=[self.inserted_row])
        error = self.client.errors.get(self.table_name)
        if error:
            raise error
        rows = self.client.rows[self.table_name]
        return SimpleNamespace(data=rows[self.offset : self.offset + self.limit])


class FakeSupabaseClient:
    def __init__(self, rows, errors=None):
        self.rows = rows
        self.errors = errors or {}
        self.selections = []
        self.orders = []
        self.insertions = []

    def table(self, table_name):
        return FakeSupabaseQuery(self, table_name)


class CommunityServiceTests(unittest.TestCase):
    def test_inserts_shared_post_with_the_supabase_schema_columns(self):
        client = FakeSupabaseClient({})
        with patch.object(community_service, "_service_role_client", return_value=client):
            community_service.insert_community_post(
                branch="CV",
                author_name="Test Student",
                author_email="student@example.com",
                academic_year="1st Year",
                content="Sharing a study tip",
                image_url="community/post.png",
                created_at="2026-12-21T08:30:00+00:00",
            )

        self.assertEqual(len(client.insertions), 1)
        table_name, row = client.insertions[0]
        self.assertEqual(table_name, "community_posts")
        self.assertEqual(
            row,
            {
                "branch": "CV",
                "author_name": "Test Student",
                "author_email": "student@example.com",
                "academic_year": "1st Year",
                "content": "Sharing a study tip",
                "image_url": "community/post.png",
                "likes_count": 0,
                "created_at": "2026-12-21T08:30:00+00:00",
            },
        )

    def test_reads_all_shared_posts_replies_and_profiles(self):
        client = FakeSupabaseClient(
            {
                "community_posts": [
                    {
                        "id": "post-1",
                        "branch": "CSE",
                        "author_name": "Post Author",
                        "author_email": "author@example.com",
                        "academic_year": "2025-2026",
                        "content": "Shared post",
                        "image_url": None,
                        "likes_count": 3,
                        "created_at": "2026-12-20T10:00:00Z",
                    },
                    {
                        "id": "post-2",
                        "branch": "ECE",
                        "author_name": "Another Author",
                        "author_email": "other@example.com",
                        "academic_year": "2025-2026",
                        "content": "Second shared post",
                        "image_url": None,
                        "likes_count": 0,
                        "created_at": "2026-12-19T10:00:00Z",
                    },
                ],
                "community_replies": [
                    {
                        "id": "reply-1",
                        "post_id": "post-1",
                        "author_name": "Reply Author",
                        "author_email": "reply@example.com",
                        "academic_year": "2025-2026",
                        "content": "Shared reply",
                        "created_at": "2026-12-20T10:30:00Z",
                    }
                ],
                "user_profiles": [
                    {
                        "user_id": "profile-1",
                        "email": "author@example.com",
                        "full_name": "Profile Author",
                        "branch": "CSE",
                        "semester": "4",
                    },
                    {
                        "user_id": "profile-2",
                        "email": "reply@example.com",
                        "full_name": "Profile Reply Author",
                        "branch": "ECE",
                        "semester": "2",
                    },
                ],
            }
        )
        with (
            patch.object(community_service, "_service_role_client", return_value=client),
            self.assertLogs("services.community_service", level="WARNING") as logs,
        ):
            posts = community_service.list_community_posts()

        self.assertIn(
            "Supabase community_posts rows returned: 2",
            "\n".join(logs.output),
        )
        self.assertEqual([post.content for post in posts], [
            "Shared post",
            "Second shared post",
        ])
        self.assertEqual(posts[0].author.full_name, "Profile Author")
        self.assertEqual(posts[0].author.semester, "4")
        self.assertEqual(posts[0].replies[0].content, "Shared reply")
        self.assertEqual(posts[0].replies[0].author.full_name, "Profile Reply Author")
        self.assertEqual(posts[0].likes_count, 3)
        self.assertEqual(
            client.orders,
            [
                ("community_posts", "created_at", True),
                ("community_replies", "created_at", False),
            ],
        )
        self.assertEqual(
            {table for table, _ in client.selections},
            {"community_posts", "community_replies", "user_profiles"},
        )
        self.assertEqual(
            client.selections,
            [
                (
                    "community_posts",
                    "id,branch,author_name,author_email,academic_year,content,"
                    "image_url,likes_count,created_at",
                ),
                (
                    "community_replies",
                    "id,post_id,author_name,author_email,academic_year,content,"
                    "created_at",
                ),
                ("user_profiles", "user_id,email,full_name,branch,semester"),
            ],
        )

    def test_reads_paginated_results_without_owner_filters(self):
        rows = [
            {
                "id": "post-" + str(index),
                "branch": "CSE",
                "author_name": "Author",
                "author_email": "author@example.com",
                "academic_year": "2025-2026",
                "content": f"Post {index}",
                "image_url": None,
                "likes_count": 0,
                "created_at": "2026-12-20T10:00:00Z",
            }
            for index in range(3)
        ]
        client = FakeSupabaseClient(
            {"community_posts": rows, "community_replies": [], "user_profiles": []}
        )
        with (
            patch.object(community_service, "PAGE_SIZE", 2),
            patch.object(community_service, "_service_role_client", return_value=client),
        ):
            posts = community_service.list_community_posts()

        self.assertEqual(len(posts), 3)
        self.assertEqual(
            [post.content for post in posts],
            ["Post 0", "Post 1", "Post 2"],
        )

    def test_profile_lookup_failure_logs_and_keeps_posts_visible(self):
        client = FakeSupabaseClient(
            {
                "community_posts": [{
                    "id": "post-1",
                    "branch": "CSE",
                    "author_name": "Stored Author",
                    "author_email": "author@example.com",
                    "academic_year": "2025-2026",
                    "content": "Post without profile",
                    "image_url": None,
                    "likes_count": 0,
                    "created_at": "2026-12-20T10:00:00Z",
                }],
                "community_replies": [],
                "user_profiles": [],
            },
            errors={"user_profiles": RuntimeError("profile access denied")},
        )
        with (
            patch.object(community_service, "_service_role_client", return_value=client),
            self.assertLogs("services.community_service", level="ERROR") as logs,
        ):
            posts = community_service.list_community_posts()

        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].content, "Post without profile")
        self.assertEqual(posts[0].author.full_name, "Stored Author")
        self.assertIn("profile access denied", "\n".join(logs.output))

    def test_missing_profile_row_uses_stored_author_name(self):
        client = FakeSupabaseClient({
            "community_posts": [{
                "id": "post-1",
                "branch": "CSE",
                "author_name": "Stored Author",
                "author_email": "author@example.com",
                "academic_year": "2025-2026",
                "content": "Post without matching profile",
                "image_url": None,
                "likes_count": 0,
                "created_at": "2026-12-20T10:00:00Z",
            }],
            "community_replies": [],
            "user_profiles": [],
        })
        with patch.object(community_service, "_service_role_client", return_value=client):
            posts = community_service.list_community_posts()

        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].author.full_name, "Stored Author")
