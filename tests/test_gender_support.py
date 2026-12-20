import unittest
from types import SimpleNamespace
from unittest.mock import patch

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


class MissingRoleProfileWriteQuery:
    def __init__(self):
        self.payload = None

    def update(self, payload):
        self.payload = dict(payload)
        return self

    def eq(self, *_args):
        return self

    def execute(self):
        raise RuntimeError("Could not find the 'role' column in the schema cache")


class MissingRoleProfileWriteClient:
    def __init__(self):
        self.query = MissingRoleProfileWriteQuery()

    def table(self, _table_name):
        return self.query


class MissingDesignationProfileWriteQuery:
    def __init__(self):
        self.payloads = []
        self.payload = None

    def update(self, payload):
        self.payload = dict(payload)
        self.payloads.append(self.payload)
        return self

    def eq(self, *_args):
        return self

    def execute(self):
        if "designation" in self.payload:
            raise RuntimeError(
                "Could not find the 'designation' column in the schema cache"
            )
        return SimpleNamespace(data=[{"user_id": USER_ID}])


class MissingDesignationProfileWriteClient:
    def __init__(self):
        self.query = MissingDesignationProfileWriteQuery()

    def table(self, _table_name):
        return self.query


class ProfileCreateQuery:
    def __init__(self):
        self.payload = None

    def select(self, *_args):
        return self

    def eq(self, *_args):
        return self

    def ilike(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def upsert(self, payload, **_kwargs):
        self.payload = dict(payload)
        return self

    def execute(self):
        return SimpleNamespace(data=[])


class ProfileCreateClient:
    def __init__(self):
        self.query = ProfileCreateQuery()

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

    def test_teacher_profile_is_not_saved_without_a_role_column(self):
        client = MissingRoleProfileWriteClient()
        payload = {
            "user_id": USER_ID,
            "email": "teacher@example.com",
            "gender": "boy",
            "role": "teacher",
        }

        with self.assertRaisesRegex(RuntimeError, "role column is required"):
            auth_service._write_profile_with_compatibility(
                client,
                payload,
                {"user_id": USER_ID},
                None,
            )

        self.assertEqual(client.query.payload["role"], "teacher")

    def test_teacher_role_survives_when_only_designation_column_is_missing(self):
        client = MissingDesignationProfileWriteClient()
        payload = {
            "user_id": USER_ID,
            "email": "teacher@example.com",
            "role": "teacher",
            "designation": "Professor",
        }

        auth_service._write_profile_with_compatibility(
            client,
            payload,
            {"user_id": USER_ID},
            None,
        )

        self.assertEqual(len(client.query.payloads), 2)
        self.assertEqual(client.query.payloads[1]["role"], "teacher")
        self.assertNotIn("designation", client.query.payloads[1])

    def test_teacher_role_is_included_in_the_supabase_profile_write(self):
        client = ProfileCreateClient()
        profile = {
            "user_id": USER_ID,
            "email": "teacher@example.com",
            "full_name": "Ada Faculty",
            "branch": "CSE",
            "semester": 3,
            "role": "teacher",
            "designation": "Professor",
        }

        with patch.object(
            auth_service,
            "_profile_admin_client",
            return_value=client,
        ):
            auth_service.save_user_profile(profile)

        self.assertEqual(client.query.payload["role"], "teacher")
        self.assertEqual(client.query.payload["designation"], "Professor")
