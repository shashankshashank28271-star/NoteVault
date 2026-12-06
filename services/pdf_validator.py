"""
PDF Validation Service
Enforces strict multi-layer security and integrity checks for uploaded academic notes:
1. File existence and size limits.
2. File extension validation.
3. Magic byte signature check (%PDF-).
4. SHA-256 cryptographic hash computation for deduplication.
5. PyMuPDF (fitz) structural parsing: encryption, corrupt pages, page count.
"""

import hashlib
import os
from models.models import Note

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB max limit


def validate_pdf_file(file_storage, check_duplicate=True):
    """
    Validates an incoming Werkzeug FileStorage object.
    
    Returns:
        tuple: (is_valid: bool, error_message: str or None, metadata: dict or None)
    """
    if not file_storage or not file_storage.filename:
        return False, "No file was selected for upload.", None

    filename = file_storage.filename.strip()

    # 1. Extension check
    _, ext = os.path.splitext(filename)
    if ext.lower() != ".pdf":
        return False, "Invalid file format. Only PDF documents (.pdf) are permitted.", None

    # Read binary stream
    file_bytes = file_storage.read()
    file_size = len(file_bytes)

    # Reset stream pointer
    file_storage.seek(0)

    # 2. Size check
    if file_size == 0:
        return False, "The selected file is empty (0 bytes).", None

    if file_size > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        return False, f"File exceeds the maximum allowed size of {max_mb} MB.", None

    # 3. Magic Header check
    # All valid PDF files begin with '%PDF-' within the first 1024 bytes
    header_sample = file_bytes[:1024]
    if b"%PDF-" not in header_sample:
        return False, "Invalid file signature. The uploaded file is not a valid PDF document.", None

    # 4. SHA-256 Checksum Calculation
    sha256_hash = hashlib.sha256(file_bytes).hexdigest()

    # 5. Duplicate Check
    if check_duplicate:
        existing_duplicate = Note.query.filter_by(file_hash=sha256_hash).first()
        if existing_duplicate:
            return (
                False,
                f"Duplicate document detected! This identical PDF has already been uploaded "
                f"under the title '{existing_duplicate.title}'.",
                None,
            )

    # 6. PyMuPDF (fitz) Deep Validation
    try:
        import pymupdf as fitz

        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return False, f"PDF verification failed: The file is corrupted or unreadable ({str(exc)}).", None

    try:
        # Check if password-protected
        if doc.is_encrypted:
            doc.close()
            return False, "Password-protected or encrypted PDFs cannot be uploaded.", None

        page_count = doc.page_count
        if page_count < 1:
            doc.close()
            return False, "The PDF file contains no pages.", None

        # Test reading the first page to confirm structure is not corrupt
        try:
            page = doc.load_page(0)
            _ = page.get_text("text")[:200]
        except Exception:
            doc.close()
            return False, "The PDF structure is damaged and could not be rendered.", None

        metadata = {
            "page_count": page_count,
            "file_size": file_size,
            "file_hash": sha256_hash,
            "original_filename": filename,
        }

        doc.close()
        return True, None, metadata

    except Exception as exc:
        if not doc.is_closed:
            doc.close()
        return False, f"Error validating PDF contents: {str(exc)}", None
