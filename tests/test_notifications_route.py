import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class NotificationsRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.user = SimpleNamespace(
            auth_user_id="notification-owner",
            id=7,
            email="owner@example.com",
        )
        with self.client.session_transaction() as browser_session:
            browser_session.update({
                "user_id": "notification-owner",
                "email": "owner@example.com",
                "local_user_id": 7,
                "logged_in": True,
            })

    def test_notification_feed_scopes_records_and_keeps_note_links_only(self):
        notifications = [
            {
                "id": 4,
                "title": "Requested Note Uploaded",
                "message": "Your request is ready.",
                "link_url": "/notes/90/view",
                "is_read": False,
                "created_at": "2026-12-20T12:00:00+00:00",
            },
            {
                "id": 5,
                "title": "Unexpected destination",
                "message": "Ignore this link.",
                "link_url": "https://example.com/",
                "is_read": False,
            },
        ]
        with (
            patch.object(app_module, "get_current_user", return_value=self.user),
            patch.object(
                app_module,
                "list_user_notifications",
                return_value=(notifications, 1),
            ) as list_notifications,
        ):
            response = self.client.get("/api/notifications")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["unread_count"], 1)
        self.assertEqual([item["id"] for item in payload["notifications"]], [4])
        list_notifications.assert_called_once_with("notification-owner")

    def test_mark_read_route_uses_authenticated_user_scope(self):
        with (
            patch.object(app_module, "get_current_user", return_value=self.user),
            patch.object(
                app_module,
                "mark_notification_read",
                return_value=True,
            ) as mark_read,
        ):
            response = self.client.post("/api/notifications/4/read")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True})
        mark_read.assert_called_once_with(4, "notification-owner")


if __name__ == "__main__":
    unittest.main()
