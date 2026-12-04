import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
IS_VERCEL = bool(os.environ.get("VERCEL"))


class Config:
    IS_VERCEL = IS_VERCEL
    SECRET_KEY = (
        os.environ.get("NOTEVAULT_SECRET_KEY")
        or os.environ.get("SECRET_KEY")
        or "notevault-production-secret-key"
    )
    INSTANCE_DIR = "/tmp" if IS_VERCEL else os.path.join(BASE_DIR, "instance")
    UPLOAD_FOLDER = "/tmp/uploads" if IS_VERCEL else os.path.join(BASE_DIR, "uploads", "notes")
    SESSION_FILE_DIR = (
        "/tmp/flask_session"
        if IS_VERCEL
        else os.path.join(INSTANCE_DIR, "flask_session")
    )

    database_url = os.getenv("DATABASE_URL")
    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )
        SQLALCHEMY_DATABASE_URI = database_url
    else:
        SQLALCHEMY_DATABASE_URI = (
            "sqlite:////tmp/notevault.db"
            if IS_VERCEL
            else f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}"
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB max request size

    SESSION_TYPE = "filesystem"
    SESSION_PERMANENT = True
    SESSION_USE_SIGNER = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = bool(os.environ.get("VERCEL"))
    SESSION_COOKIE_PATH = "/"

    if not IS_VERCEL:
        os.makedirs(INSTANCE_DIR, exist_ok=True)
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(SESSION_FILE_DIR, exist_ok=True)
