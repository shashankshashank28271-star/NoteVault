import unittest
from unittest.mock import patch

from services import note_repository


class PublicReadCacheTests(unittest.TestCase):
    def test_top_contributors_reuses_a_copy_of_the_cached_ranking(self):
        cache_key = ("top-contributors", 87231)
        with note_repository._PUBLIC_READ_CACHE_LOCK:
            note_repository._PUBLIC_READ_CACHE.pop(cache_key, None)

        fresh_ranking = [{
            "name": "Grace Hopper",
            "email": "grace@example.com",
            "upload_count": 4,
            "avatar_url": None,
        }]
        with patch.object(
            note_repository,
            "_load_top_contributors",
            return_value=fresh_ranking,
        ) as load_ranking:
            first = note_repository.top_contributors(87231)
            first[0]["name"] = "Changed locally"
            second = note_repository.top_contributors(87231)

        with note_repository._PUBLIC_READ_CACHE_LOCK:
            note_repository._PUBLIC_READ_CACHE.pop(cache_key, None)

        load_ranking.assert_called_once_with(87231)
        self.assertEqual(second[0]["name"], "Grace Hopper")
