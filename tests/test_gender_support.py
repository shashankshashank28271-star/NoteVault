import unittest
from types import SimpleNamespace

from services import auth_service


USER_ID = "123e4567-e89b-12d3-a456-426614174000"


class ProfileReadQuery:
    def __init__(self, columns):
        self.columns = columns

    def eq(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        if "gender" in self.columns:
            raise RuntimeError(
                "Could not find the 'gender' column in the schema cache"
            )
        return SimpleNamespace(data=[{
            "user_id": USER_ID,
            "role": "teacher",
            "designation": "Professor",
        }])


class ProfileReadClient:
    def table(self, _table_name):
        return self

    def select(self, columns):
        return ProfileReadQuery(columns)


class ProfileWriteQuery:
    def __init__(self):
        self.payload = None
        self.payloads = []

    def update(self, payload):
        self.payload = dict(payload)
        self.payloads.append(self.payload)
        return self

    def eq(self, *_args):
        return self

    def execute(self):
        if "gender" in self.payload:
            raise RuntimeError(
                "Could not find the 'gender' column in the schema cache"
            )
        return SimpleNamespace(data=[{"user_id": USER_ID}])


class ProfileWriteClient:
    def __init__(self):
        self.query = ProfileWriteQuery()

    def table(self, _table_name):
        return self.query


class GenderProfileCompatibilityTests(unittest.TestCase):
    def test_profile_read_falls_back_when_gender_column_is_not_migrated(self):
        profile = auth_service._find_profile(ProfileReadClient(), USER_ID)

        self.assertEqual(profile["role"], "teacher")
        self.assertEqual(profile["designation"], "Professor")

    def test_profile_write_retries_without_gender_when_column_is_missing(self):
        client = ProfileWriteClient()
        payload = {
            "user_id": USER_ID,
            "email": "teacher@example.com",
            "gender": "girl",
            "role": "teacher",
        }

        auth_service._write_profile_with_compatibility(
            client,
            payload,
            {"user_id": USER_ID},
            None,
        )

        self.assertEqual(len(client.query.payloads), 2)
        self.assertEqual(client.query.payloads[0]["gender"], "girl")
        self.assertNotIn("gender", client.query.payloads[1])
        self.assertEqual(client.query.payloads[1]["role"], "teacher")
