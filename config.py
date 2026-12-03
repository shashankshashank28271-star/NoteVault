import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.getenv("NOTEVAULT_SECRET_KEY", "notevault-dev-secret-key-rrce-2026")

    # Database: Supports Supabase PostgreSQL when DATABASE_URL is set, otherwise falls back to local SQLite
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        SQLALCHEMY_DATABASE_URI = database_url
    else:
        INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
        os.makedirs(INSTANCE_DIR, exist_ok=True)
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Uploads Storage
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "notes")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max request size

    # Filesystem Session Management
    INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    SESSION_TYPE = "filesystem"
    SESSION_FILE_DIR = os.path.join(INSTANCE_DIR, "flask_session")
    os.makedirs(SESSION_FILE_DIR, exist_ok=True)
    SESSION_PERMANENT = True
    SESSION_USE_SIGNER = True
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
