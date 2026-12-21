"""Safe prescription image validation and local storage service."""

import uuid
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

ALLOWED_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
}


class FileValidationError(ValueError):
    """Raised when an uploaded prescription file fails safety validation."""


def validate_and_save_image(file_storage, upload_folder: str, allowed_extensions: set[str]):
    """Validate an uploaded image (extension, integrity via Pillow) and store safely.

    Returns a dictionary containing metadata about the saved file.
    """
    if file_storage is None or not file_storage.filename:
        raise FileValidationError("Please choose an image file to upload.")

    original_name = secure_filename(file_storage.filename)
    if not original_name or "." not in original_name:
        raise FileValidationError("Invalid filename. Allowed types: JPG, JPEG, PNG.")

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in allowed_extensions:
        raise FileValidationError(
            "Unsupported file type. Only JPG, JPEG, and PNG images are accepted."
        )

    # Verify the uploaded bytes are genuinely a valid JPEG or PNG image
    file_storage.stream.seek(0)
    try:
        with Image.open(file_storage.stream) as img:
            img_format = img.format
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise FileValidationError(
            "The uploaded file is not a valid or readable image."
        ) from exc

    if img_format not in ALLOWED_FORMATS:
        raise FileValidationError(
            "File content does not match a supported image format (JPG/PNG)."
        )

    normalized_ext, mime_type = ALLOWED_FORMATS[img_format]
    # Preserve 'jpeg' extension if user uploaded .jpeg, otherwise normalized ext
    save_ext = "jpeg" if (ext == "jpeg" and img_format == "JPEG") else normalized_ext
    stored_filename = f"{uuid.uuid4().hex}.{save_ext}"

    upload_dir = Path(upload_folder)
    upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = (upload_dir / stored_filename).resolve()

    # Guard against path traversal
    if upload_dir.resolve() not in target_path.parents:
        raise FileValidationError("Invalid destination path.")

    file_storage.stream.seek(0)
    file_storage.save(str(target_path))
    file_size_bytes = target_path.stat().st_size

    if file_size_bytes == 0:
        target_path.unlink(missing_ok=True)
        raise FileValidationError("Uploaded file is empty.")

    return {
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "file_path": str(target_path),
        "mime_type": mime_type,
        "file_size_bytes": file_size_bytes,
        "image_width": width,
        "image_height": height,
    }


def remove_stored_file(file_path: str, upload_folder: str) -> None:
    """Safely delete a stored upload inside the configured upload folder."""
    upload_dir = Path(upload_folder).resolve()
    target = Path(file_path).resolve()
    if upload_dir in target.parents and target.exists():
        target.unlink()
