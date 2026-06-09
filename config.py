import os
import secrets

SECRET_KEY = os.getenv("SECRET_KEY", secrets.token_hex(32))
SESSION_COOKIE_NAME = "lms_session"
SESSION_MAX_AGE = 86400 * 7  # 7 days

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "static", "uploads")
COLLATERAL_UPLOAD_DIR = os.path.join(UPLOAD_DIR, "collateral")
DOCUMENT_UPLOAD_DIR = os.path.join(UPLOAD_DIR, "documents")

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
ALLOWED_DOCUMENT_TYPES = {
    "application/pdf", "image/jpeg", "image/png",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

ITEMS_PER_PAGE = 25

APP_NAME = "Loan Management System"
CURRENCY_SYMBOL = "₹"

os.makedirs(COLLATERAL_UPLOAD_DIR, exist_ok=True)
os.makedirs(DOCUMENT_UPLOAD_DIR, exist_ok=True)
