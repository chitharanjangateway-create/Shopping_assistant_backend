"""Secure file upload helpers for product and category images."""

import os
import uuid
from werkzeug.utils import secure_filename

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}


def is_allowed_image(filename):
    """Return True if the filename has an allowed image extension."""
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_IMAGE_EXTENSIONS


def save_uploaded_image(file_storage, upload_folder, subfolder="products"):
    """Validate and save an uploaded image, returning its relative public URL path."""
    if not file_storage or not file_storage.filename:
        return None, "No image file provided."

    original_name = secure_filename(file_storage.filename)
    if not is_allowed_image(original_name):
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        return None, f"Unsupported image type. Allowed extensions: {allowed}."

    ext = original_name.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"

    target_dir = os.path.join(upload_folder, subfolder)
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, unique_name)
    file_storage.save(target_path)

    return f"/uploads/{subfolder}/{unique_name}", None
