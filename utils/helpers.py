"""
General helper utilities.
"""

import uuid
from pathlib import Path

from flask import current_app


def fits_text_column(value: str) -> bool:
    """Match the byte limit of a MySQL TEXT column."""
    return len(value.encode('utf-8')) <= 65535


def allowed_file(filename: str) -> bool:
    """Check that a filename has an allowed extension."""
    return (
        '.' in filename
        and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']
    )


def save_uploaded_file(file_storage) -> str:
    """
    Save a Werkzeug FileStorage object to the upload folder.
    Returns the unique filename used on disk.
    Raises ValueError for invalid files.
    """
    if not file_storage or file_storage.filename == '':
        raise ValueError("No file selected.")

    if not allowed_file(file_storage.filename):
        raise ValueError("Only PDF files are accepted.")

    unique_name = f"{uuid.uuid4().hex}.pdf"
    file_storage.save(get_upload_path(unique_name))

    return unique_name


def delete_file_if_exists(filename: str) -> None:
    """Remove a private upload when present."""
    if not filename:
        return
    try:
        get_upload_path(filename).unlink(missing_ok=True)
    except OSError:
        current_app.logger.warning('Could not delete a stored résumé.', exc_info=True)


def get_upload_path(filename: str) -> Path:
    """Return the absolute path for a stored upload filename."""
    return Path(current_app.config['UPLOAD_FOLDER']) / filename
