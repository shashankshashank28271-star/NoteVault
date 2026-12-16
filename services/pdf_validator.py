# Validation helpers for PDF and DOCX uploads.
# Changes here can affect which documents are accepted by the upload page.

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

# CONTROLS: Stores the max file size bytes value for this module.
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB max limit


# CONTROLS: Checks that a PDF or DOCX is supported, safe, and within the size limit.
def validate_pdf_file(file_storage, check_duplicate=True):
    """
    Validates an incoming Werkzeug FileStorage object.
    
    Returns:
        tuple: (is_valid: bool, error_message: str or None, metadata: dict or None)
    """
    if not file_storage or not file_storage.filename:
        return False, "No file was selected for upload.", None

    # CONTROLS: Stores the filename value for the validate pdf file workflow.
    filename = file_storage.filename.strip()

    # 1. Extension check
    # CONTROLS: Stores the ext value for the validate pdf file workflow.
    _, ext = os.path.splitext(filename)
    if ext.lower() != ".pdf":
        return False, "Invalid file format. Only PDF documents (.pdf) are permitted.", None

    # Read binary stream
    # CONTROLS: Stores the file bytes value for the validate pdf file workflow.
    file_bytes = file_storage.read()
    # CONTROLS: Stores the document size in bytes for the validate pdf file workflow.
    file_size = len(file_bytes)

    # Reset stream pointer
    file_storage.seek(0)

    # 2. Size check
    if file_size == 0:
        return False, "The selected file is empty (0 bytes).", None

    if file_size > MAX_FILE_SIZE_BYTES:
        # CONTROLS: Stores the max mb value for the validate pdf file workflow.
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        return False, f"File exceeds the maximum allowed size of {max_mb} MB.", None

    # 3. Magic Header check
    # All valid PDF files begin with '%PDF-' within the first 1024 bytes
    # CONTROLS: Stores the header sample value for the validate pdf file workflow.
    header_sample = file_bytes[:1024]
    if b"%PDF-" not in header_sample:
        return False, "Invalid file signature. The uploaded file is not a valid PDF document.", None

    # 4. SHA-256 Checksum Calculation
    # CONTROLS: Stores the sha256 hash value for the validate pdf file workflow.
    sha256_hash = hashlib.sha256(file_bytes).hexdigest()

    # 5. Duplicate Check
    if check_duplicate:
        # CONTROLS: Stores the existing duplicate value for the validate pdf file workflow.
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

        # CONTROLS: Stores the doc value for the validate pdf file workflow.
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return False, f"PDF verification failed: The file is corrupted or unreadable ({str(exc)}).", None

    try:
        # Check if password-protected
        if doc.is_encrypted:
            doc.close()
            return False, "Password-protected or encrypted PDFs cannot be uploaded.", None

        # CONTROLS: Stores the page count value for the validate pdf file workflow.
        page_count = doc.page_count
        if page_count < 1:
            doc.close()
            return False, "The PDF file contains no pages.", None

        # Test reading the first page to confirm structure is not corrupt
        try:
            # CONTROLS: Stores the page value for the validate pdf file workflow.
            page = doc.load_page(0)
            # CONTROLS: Reads a text sample to verify that the first PDF page is readable.
            _ = page.get_text("text")[:200]
        except Exception:
            doc.close()
            return False, "The PDF structure is damaged and could not be rendered.", None

        # CONTROLS: Stores the metadata value for the validate pdf file workflow.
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
