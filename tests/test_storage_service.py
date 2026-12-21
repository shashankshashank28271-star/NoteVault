import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from docx import Document
from services import ai_service
from services import storage_service


class CreateNoteUploadUrlTests(unittest.TestCase):
    def setUp(self):
        storage_service._notes_storage_client = None

    def tearDown(self):
        storage_service._notes_storage_client = None

    @patch.dict(
        "os.environ",
        {
            "SUPABASE_URL": "https://project.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "service-role",
        },
        clear=False,
    )
    @patch.object(storage_service, "create_client")
    def test_creates_signed_upload_url_for_random_notes_path(self, create_client):
        bucket = Mock()
        bucket.create_signed_upload_url.return_value = {
            "signedURL": "/object/upload/sign/study-materials/notes/abc.pdf?token=signed",
            "token": "signed",
        }
        client = Mock()
        client.storage.from_.return_value = bucket
        create_client.return_value = client

        result = storage_service.create_note_upload_url(
            "lecture.pdf", storage_service.MAX_UPLOAD_SIZE_BYTES
        )

        self.assertRegex(result["storage_path"], r"^notes/[0-9a-f]{32}\.pdf$")
        self.assertEqual(
            result["signed_url"],
            "https://project.supabase.co/storage/v1"
            "/object/upload/sign/study-materials/notes/abc.pdf?token=signed",
        )
        self.assertEqual(result["token"], "signed")
        create_client.assert_called_once_with(
            "https://project.supabase.co", "service-role"
        )
        client.storage.from_.assert_called_once_with("study-materials")
        bucket.create_signed_upload_url.assert_called_once_with(
            result["storage_path"]
        )

    @patch.object(storage_service, "create_client")
    def test_rejects_unsupported_extensions_and_invalid_sizes(self, create_client):
        invalid_requests = (
            ("lecture.doc", 1024),
            ("lecture.pdf", 0),
            ("lecture.pdf", storage_service.MAX_UPLOAD_SIZE_BYTES + 1),
        )
        for file_name, file_size in invalid_requests:
            with self.subTest(file_name=file_name, file_size=file_size):
                with self.assertRaises(ValueError):
                    storage_service.create_note_upload_url(file_name, file_size)
        create_client.assert_not_called()

    def test_rejects_files_over_25_mb_with_friendly_message(self):
        with self.assertRaisesRegex(
            ValueError,
            "File is larger than 25 MB. Please compress it and upload again.",
        ):
            storage_service.create_note_upload_url(
                "lecture.pdf",
                storage_service.MAX_UPLOAD_SIZE_BYTES + 1,
            )


class ServiceRoleClientTests(unittest.TestCase):
    def setUp(self):
        self.previous_client = storage_service._service_role_client_instance
        storage_service._service_role_client_instance = None

    def tearDown(self):
        storage_service._service_role_client_instance = self.previous_client

    def test_requires_service_role_key_instead_of_falling_back_to_public_key(self):
        with (
            patch.dict(
                "os.environ",
                {
                    "SUPABASE_URL": "https://project.supabase.co",
                    "SUPABASE_KEY": "public-key",
                    "SUPABASE_SERVICE_ROLE_KEY": "",
                },
                clear=False,
            ),
            patch.object(storage_service, "create_client") as create_client,
        ):
            with self.assertRaisesRegex(RuntimeError, "SUPABASE_SERVICE_ROLE_KEY"):
                storage_service._service_role_client()

        create_client.assert_not_called()

    def test_creates_service_role_client(self):
        client = Mock()
        with (
            patch.dict(
                "os.environ",
                {
                    "SUPABASE_URL": "https://project.supabase.co",
                    "SUPABASE_SERVICE_ROLE_KEY": "service-role-key",
                },
                clear=False,
            ),
            patch.object(
                storage_service,
                "create_client",
                return_value=client,
            ) as create_client,
        ):
            result = storage_service._service_role_client()

        self.assertIs(result, client)
        create_client.assert_called_once_with(
            "https://project.supabase.co",
            "service-role-key",
        )


class NoteStorageTests(unittest.TestCase):
    def test_verifies_normalized_path_in_study_materials_bucket(self):
        bucket = Mock()
        client = Mock()
        client.storage.from_.return_value = bucket

        with patch.object(storage_service, "_notes_client", return_value=client):
            path = storage_service.verify_note_upload(
                "/study-materials/study-materials/notes/example.pdf"
            )

        self.assertEqual(path, "notes/example.pdf")
        client.storage.from_.assert_called_once_with("study-materials")
        bucket.info.assert_called_once_with("notes/example.pdf")

    def test_downloads_and_deletes_from_study_materials_bucket(self):
        bucket = Mock()
        bucket.download.return_value = b"%PDF-1.7"
        client = Mock()
        client.storage.from_.return_value = bucket
        with patch.object(storage_service, "_notes_client", return_value=client):
            self.assertEqual(
                storage_service.download_pdf("notes/example.pdf"),
                b"%PDF-1.7",
            )
            storage_service.delete_pdf("notes/example.pdf")

        client.storage.from_.assert_called_with("study-materials")
        bucket.download.assert_called_once_with("notes/example.pdf")
        bucket.remove.assert_called_once_with(["notes/example.pdf"])

    def test_creates_shared_signed_url_from_study_materials_storage(self):
        bucket = Mock()
        bucket.create_signed_url.return_value = {
            "signedURL": "/object/sign/study-materials/notes/other-user.pdf?token=signed"
        }
        client = Mock()
        client.storage.from_.return_value = bucket

        with (
            patch.dict("os.environ", {"SUPABASE_URL": "https://project.supabase.co"}),
            patch.object(storage_service, "_notes_client", return_value=client),
        ):
            url = storage_service.create_pdf_url(
                "/study-materials/study-materials/notes/other-user.pdf"
            )

        self.assertEqual(
            url,
            "https://project.supabase.co/storage/v1"
            "/object/sign/study-materials/notes/other-user.pdf?token=signed",
        )
        client.storage.from_.assert_called_once_with("study-materials")
        bucket.create_signed_url.assert_called_once_with(
            "notes/other-user.pdf",
            storage_service.SIGNED_URL_TTL_SECONDS,
        )


class AvatarStorageTests(unittest.TestCase):
    def test_uploads_avatar_to_public_bucket_with_overwrite_and_cache_buster(self):
        bucket = Mock()
        bucket.get_public_url.return_value = (
            "https://project.supabase.co/storage/v1/object/public/"
            "avatars/12345678-1234-1234-1234-123456789012/avatar.png"
        )
        client = Mock()
        client.storage.list_buckets.return_value = [{"name": "avatars"}]
        client.storage.from_.return_value = bucket
        image_bytes = b"\x89PNG\r\n\x1a\nvalid-png-data"

        with (
            patch.object(storage_service, "_client", return_value=client),
            patch.object(storage_service, "time", return_value=123.456),
        ):
            avatar_url = storage_service.upload_avatar(
                "12345678-1234-1234-1234-123456789012",
                "profile.png",
                image_bytes,
                "image/png",
            )

        self.assertTrue(avatar_url.endswith("?v=123456"))
        client.storage.from_.assert_called_once_with("avatars")
        bucket.upload.assert_called_once_with(
            "12345678-1234-1234-1234-123456789012/avatar.png",
            image_bytes,
            {
                "content-type": "image/png",
                "upsert": "true",
                "cache-control": "3600",
            },
        )

    def test_rejects_invalid_avatar_type_and_oversized_images(self):
        with self.assertRaisesRegex(ValueError, "PNG, JPG, JPEG, or WEBP"):
            storage_service.upload_avatar(
                "12345678-1234-1234-1234-123456789012",
                "profile.gif",
                b"GIF89a",
                "image/gif",
            )
        with self.assertRaisesRegex(ValueError, "2 MB or smaller"):
            storage_service.upload_avatar(
                "12345678-1234-1234-1234-123456789012",
                "profile.png",
                b"\x89PNG\r\n\x1a\n" + b"x" * storage_service.MAX_AVATAR_FILE_SIZE_BYTES,
                "image/png",
            )


class ExtractDocumentTextTests(unittest.TestCase):
    def test_extracts_pdf_text_from_downloaded_supabase_bytes(self):
        import pymupdf as fitz

        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), "Stored PDF lecture text")
        file_bytes = document.tobytes()
        document.close()

        with patch.object(
            ai_service,
            "download_pdf",
            return_value=file_bytes,
        ) as download:
            result = ai_service.extract_document_text(
                "notes/0123456789abcdef0123456789abcdef.pdf",
                "0123456789abcdef0123456789abcdef.pdf",
                include_file_bytes=True,
            )

        download.assert_called_once_with(
            "notes/0123456789abcdef0123456789abcdef.pdf"
        )
        self.assertIn("Stored PDF lecture text", result["extracted_text"])
        self.assertEqual(result["file_size"], len(file_bytes))
        self.assertEqual(result["file_bytes"], file_bytes)

    def test_extracts_docx_text_after_fetching_from_supabase_storage(self):
        document = Document()
        document.add_paragraph("Stored lecture text")
        file_buffer = BytesIO()
        document.save(file_buffer)

        with patch.object(
            ai_service, "download_pdf", return_value=file_buffer.getvalue()
        ) as download:
            result = ai_service.extract_document_text(
                "notes/0123456789abcdef0123456789abcdef.docx",
                "0123456789abcdef0123456789abcdef.docx",
            )

        download.assert_called_once_with("notes/0123456789abcdef0123456789abcdef.docx")
        self.assertIn("Stored lecture text", result["extracted_text"])
        self.assertEqual(result["content_type"], (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ))


if __name__ == "__main__":
    unittest.main()
