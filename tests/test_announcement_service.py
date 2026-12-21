import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services import announcement_service


class AnnouncementServiceTests(unittest.TestCase):
    def test_feed_filters_targets_by_branch_semester_and_section(self):
        response = SimpleNamespace(data=[
            {
                "id": 1,
                "target_branch": "all",
                "target_semester": None,
                "target_section": "all",
                "semester": 7,
                "message": "All campus",
            },
            {
                "id": 2,
                "target_branch": "CSE",
                "target_semester": 3,
                "target_section": "A",
                "message": "Matching class",
            },
            {
                "id": 3,
                "target_branch": "CSE",
                "target_semester": 3,
                "target_section": "B",
                "message": "Different section",
            },
            {
                "id": 4,
                "target_branch": "ECE",
                "target_semester": 3,
                "target_section": "A",
                "message": "Different branch",
            },
        ])
        query = Mock()
        query.select.return_value = query
        query.order.return_value = query
        query.limit.return_value = query
        query.execute.return_value = response
        client = Mock()
        client.table.return_value = query

        with patch.object(announcement_service, "_client", return_value=client):
            rows = announcement_service.list_class_announcements(
                {"CSE"},
                3,
                "Section A",
            )

        self.assertEqual([row["id"] for row in rows], [1, 2])

    def test_new_announcements_store_explicit_audience_targets(self):
        query = Mock()
        query.insert.return_value = query
        query.execute.return_value = SimpleNamespace(data=[{"id": 11}])
        client = Mock()
        client.table.return_value = query

        with patch.object(announcement_service, "_client", return_value=client):
            result = announcement_service.create_class_announcement(
                "teacher-uuid",
                "CSE",
                3,
                "Module test",
                target_branch="CSE",
                target_semester=3,
                target_section="A",
            )

        payload = query.insert.call_args.args[0]
        self.assertEqual(result["id"], 11)
        self.assertEqual(payload["target_branch"], "CSE")
        self.assertEqual(payload["target_semester"], 3)
        self.assertEqual(payload["target_section"], "A")


if __name__ == "__main__":
    unittest.main()
