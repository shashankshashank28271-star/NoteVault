# Application and environment settings used by NoteVault services.
# Changes here can affect database access, authentication, and storage connections.

import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

# CONTROLS: Stores the absolute project folder path for this module.
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# CONTROLS: Stores the is vercel value for this module.
IS_VERCEL = bool(os.environ.get("VERCEL"))
# CONTROLS: Stores the secret key value for this module.
SECRET_KEY = (
    os.environ.get("NOTEVAULT_SECRET_KEY")
    or os.environ.get("SECRET_KEY")
    or "notevault-prod-static-key-2026"
)


# CONTROLS: Defines the Config class used by NoteVault.
class Config:
    # CONTROLS: Stores the is vercel value for the Config database model or settings class.
    IS_VERCEL = IS_VERCEL
    # CONTROLS: Stores the secret key value for the Config database model or settings class.
    SECRET_KEY = SECRET_KEY
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    AI_PRIMARY_PROVIDER = os.getenv("AI_PRIMARY_PROVIDER", "groq").strip().lower()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    AI_PROVIDER_BUDGET_SECONDS = os.getenv("AI_PROVIDER_BUDGET_SECONDS")
    # CONTROLS: Stores the instance dir value for the Config database model or settings class.
    INSTANCE_DIR = "/tmp" if IS_VERCEL else os.path.join(BASE_DIR, "instance")

    # CONTROLS: Stores the database url value for the Config database model or settings class.
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        if database_url.startswith("postgres://"):
            # CONTROLS: Stores the database url value for the Config database model or settings class.
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        if database_url.startswith("postgresql://"):
            # CONTROLS: Stores the database url value for the Config database model or settings class.
            database_url = database_url.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )
        # CONTROLS: Stores the sqlalchemy database uri value for the Config database model or settings class.
        SQLALCHEMY_DATABASE_URI = database_url
    else:
        # CONTROLS: Stores the sqlalchemy database uri value for the Config database model or settings class.
        SQLALCHEMY_DATABASE_URI = (
            "sqlite:////tmp/notevault.db"
            if IS_VERCEL
            else f"sqlite:///{os.path.join(INSTANCE_DIR, 'notevault.db')}"
        )

    # CONTROLS: Stores the sqlalchemy track modifications value for the Config database model or settings class.
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # CONTROLS: Stores the maximum request body size for the Config database model or settings class.
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024

    # CONTROLS: Stores the session permanent value for the Config database model or settings class.
    SESSION_PERMANENT = True
    # CONTROLS: Stores the permanent session lifetime value for the Config database model or settings class.
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    # CONTROLS: Stores the session cookie httponly value for the Config database model or settings class.
    SESSION_COOKIE_HTTPONLY = True
    # CONTROLS: Stores the session cookie samesite value for the Config database model or settings class.
    SESSION_COOKIE_SAMESITE = "Lax"
    # CONTROLS: Stores the session cookie secure value for the Config database model or settings class.
    SESSION_COOKIE_SECURE = bool(os.environ.get("VERCEL"))
    # CONTROLS: Stores the session cookie path value for the Config database model or settings class.
    SESSION_COOKIE_PATH = "/"

    if not IS_VERCEL:
        os.makedirs(INSTANCE_DIR, exist_ok=True)
