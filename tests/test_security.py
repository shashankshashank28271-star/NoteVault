import json
import os
import re
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from app import (
    _RATE_LIMIT_BUCKETS,
    _RATE_LIMIT_LOCK,
    app,
    consume_rate_limit,
)
from services.storage_service import upload_file, validate_document_signature


class SecurityHardeningTests(unittest.TestCase):
    def test_rate_limit_blocks_the_request_after_the_configured_threshold(self):
        previous_testing = app.config["TESTING"]
        identity = f"rate-limit-test-{uuid.uuid4().hex}"
        key = ("auth", identity)
        app.config["TESTING"] = False
        try:
            with patch("app.monotonic", side_effect=range(11)):
                for _ in range(10):
                    self.assertIsNone(consume_rate_limit("auth", identity, 10, 60))
                retry_after = consume_rate_limit("auth", identity, 10, 60)
            self.assertGreater(retry_after, 0)
        finally:
            with _RATE_LIMIT_LOCK:
                _RATE_LIMIT_BUCKETS.pop(key, None)
            app.config["TESTING"] = previous_testing

    def test_login_route_returns_429_when_limiter_blocks_it(self):
        with patch("app.consume_rate_limit", return_value=30):
            response = app.test_client().post("/login", data={})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "30")

    def test_document_signatures_and_filenames_are_validated_before_storage(self):
        safe_name, extension = validate_document_signature(
            "../Exam Notes.PDF",
            b"%PDF-1.7",
        )
        self.assertEqual(safe_name, "Exam_Notes.PDF")
        self.assertEqual(extension, ".pdf")
        self.assertEqual(
            validate_document_signature("week 1.docx", b"PK\x03\x04data")[1],
            ".docx",
        )
        self.assertEqual(
            validate_document_signature("old-notes.doc", b"\xd0\xcf\x11\xe0data")[1],
            ".doc",
        )

        with patch("services.storage_service._client") as storage_client:
            with self.assertRaisesRegex(ValueError, "Invalid file signature"):
                upload_file(b"not a PDF", "spoofed.pdf", "application/pdf")
        storage_client.assert_not_called()

    def test_security_headers_and_template_escaping_requirements(self):
        repo_root = Path(__file__).resolve().parents[1]
        vercel_config = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
        configured_headers = {
            header["key"]: header["value"]
            for header in vercel_config["headers"][0]["headers"]
        }
        self.assertEqual(configured_headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(configured_headers["X-Frame-Options"], "DENY")
        self.assertEqual(
            configured_headers["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )
        self.assertEqual(
            configured_headers["Strict-Transport-Security"],
            "max-age=63072000; includeSubDomains; preload",
        )

        for template in ("community.html", "find_notes.html", "dashboard.html"):
            contents = (repo_root / "templates" / template).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\|\s*safe\b", contents), template)

    def test_upload_limit_and_session_cookie_flags_are_configured(self):
        self.assertEqual(app.config["MAX_CONTENT_LENGTH"], 25 * 1024 * 1024)
        self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertEqual(
            app.config["SESSION_COOKIE_SECURE"],
            bool(os.environ.get("VERCEL")),
        )

        response = app.test_client().get("/upload")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_rls_migration_uses_supabase_branch_column_and_guards_schema(self):
        migration = (
            Path(__file__).resolve().parents[1]
            / "supabase"
            / "migrations"
            / "20261206_enable_rls_policies.sql"
        ).read_text(encoding="utf-8")

        self.assertIn("community_posts.branch", migration)
        self.assertNotIn("community_posts.branch_code", migration)
        self.assertIn("information_schema.columns", migration)
