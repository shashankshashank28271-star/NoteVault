import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from services import note_request_service


class NoteRequestServiceTests(unittest.TestCase):
    def test_fulfillment_matches_all_academic_fields_case_insensitively(self):
        client = Mock()
        requests_table = Mock()
        read_query = Mock()
        read_query.eq.return_value = read_query
        read_query.range.return_value = read_query
        read_query.execute.return_value = SimpleNamespace(data=[
            {
                "id": 31,
                "user_id": "student-one",
                "subject_code": "B25CS101",
                "module_number": "Module 2",
                "branch": "CSE",
                "semester": "Sem 3",
                "status": "open",
            },
            {
                "id": 32,
                "user_id": "student-two",
                "subject_code": "B25CS101",
                "module_number": "Module 3",
                "branch": "CSE",
                "semester": "Sem 3",
                "status": "open",
            },
        ])
        update_query = Mock()
        update_query.eq.return_value = update_query
        update_query.execute.return_value = SimpleNamespace(data=[{"id": 31}])
        requests_table.select.return_value = read_query
        requests_table.update.return_value = update_query
        client.table.return_value = requests_table
        note = SimpleNamespace(
            id=90,
            subject_code="b25cs101",
            module_number=" module 2 ",
            branch="cse",
            semester="SEM 3",
        )

        with patch.object(note_request_service, "_client", return_value=client):
            fulfilled = note_request_service.fulfill_matching_note_requests(
                note,
                "/notes/90/view",
            )

        self.assertEqual([row["id"] for row in fulfilled], [31])
        requests_table.update.assert_called_once_with({
            "status": "fulfilled",
            "fulfilled_note_id": 90,
            "fulfilled_note_url": "/notes/90/view",
        })
        self.assertEqual(update_query.eq.call_args_list, [
            call("id", 31),
            call("status", "open"),
        ])

    def test_notification_reads_and_marks_are_scoped_to_the_owner(self):
        client = Mock()
        notifications_table = Mock()
        unread_query = Mock()
        unread_query.eq.return_value = unread_query
        unread_query.execute.return_value = SimpleNamespace(count=2)
        list_query = Mock()
        list_query.eq.return_value = list_query
        list_query.order.return_value = list_query
        list_query.limit.return_value = list_query
        notifications = [{
            "id": 9,
            "title": "Requested Note Uploaded",
            "message": "Your request is ready.",
            "link_url": "/notes/90/view",
            "is_read": False,
        }]
        list_query.execute.return_value = SimpleNamespace(data=notifications)
        notifications_table.select.side_effect = [unread_query, list_query]
        update_query = Mock()
        update_query.eq.return_value = update_query
        update_query.execute.return_value = SimpleNamespace(data=[{"id": 9}])
        notifications_table.update.return_value = update_query
        client.table.return_value = notifications_table

        with patch.object(note_request_service, "_client", return_value=client):
            rows, unread_count = note_request_service.list_user_notifications(
                "owner-auth-id"
            )
            marked = note_request_service.mark_notification_read(9, "owner-auth-id")

        self.assertEqual(rows, notifications)
        self.assertEqual(unread_count, 2)
        self.assertTrue(marked)
        self.assertEqual(unread_query.eq.call_args_list, [
            call("user_id", "owner-auth-id"),
            call("is_read", False),
        ])
        self.assertEqual(update_query.eq.call_args_list, [
            call("id", 9),
            call("user_id", "owner-auth-id"),
        ])

    def test_create_notification_inserts_exact_account_message(self):
        client = Mock()
        notifications_table = Mock()
        insert_query = Mock()
        insert_query.select.return_value = insert_query
        insert_query.execute.return_value = SimpleNamespace(data=[{"id": 10}])
        notifications_table.insert.return_value = insert_query
        client.table.return_value = notifications_table

        with patch.object(note_request_service, "_client", return_value=client):
            notification = note_request_service.create_user_notification(
                "teacher-auth-id",
                "Teacher Account Approved",
                "Your teacher account has been approved! Teacher tools are now unlocked.",
                "/dashboard",
            )

        self.assertEqual(notification, {"id": 10})
        notifications_table.insert.assert_called_once_with({
            "user_id": "teacher-auth-id",
            "title": "Teacher Account Approved",
            "message": "Your teacher account has been approved! Teacher tools are now unlocked.",
            "link_url": "/dashboard",
        })


if __name__ == "__main__":
    unittest.main()
