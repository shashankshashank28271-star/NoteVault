import base64
import hashlib
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from flask import session
from cryptography.fernet import Fernet

from models import SupabaseAuthSession, db


USER_PROFILES_TABLE = "user_profiles"
SECTION_OPTIONS = ("Section A", "Section B", "Section C", "Section D")
SEMESTER_ACADEMIC_YEAR = {
    1: "1st Year",
    2: "1st Year",
    3: "2nd Year",
    4: "2nd Year",
    5: "3rd Year",
    6: "3rd Year",
    7: "4th Year",
    8: "4th Year",
}


def academic_year_for_semester(semester):
    match = re.fullmatch(
        r"(?:SEM(?:ESTER)?\s*)?([1-8])",
        str(semester or "").strip(),
        re.IGNORECASE,
    )
    if not match:
        raise ValueError("Choose a valid semester to determine the academic year.")
    return SEMESTER_ACADEMIC_YEAR[int(match.group(1))]


def _supabase_credentials():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = (
        os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    )
    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Supabase Auth is not configured. Set SUPABASE_URL and "
            "SUPABASE_ANON_KEY or SUPABASE_KEY."
        )
    return supabase_url, supabase_key


@lru_cache(maxsize=1)
def _auth_client():
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions, SyncSupportedStorage

    class FlaskPkceStorage(SyncSupportedStorage):
        def get_item(self, key):
            if not key.endswith("-code-verifier"):
                return None
            return session.get("pkce_code_verifier")

        def set_item(self, key, value):
            if key.endswith("-code-verifier"):
                session["pkce_code_verifier"] = value

        def remove_item(self, key):
            if key.endswith("-code-verifier"):
                session.pop("pkce_code_verifier", None)

    supabase_url, supabase_key = _supabase_credentials()
    options = SyncClientOptions(persist_session=False)
    options.storage = FlaskPkceStorage()
    return create_client(supabase_url, supabase_key, options=options)


def sign_in_with_password(email, password):
    return _auth_client().auth.sign_in_with_password(
        {"email": email, "password": password}
    )


def sign_up_with_password(email, password, email_redirect_to):
    return _auth_client().auth.sign_up({
        "email": email,
        "password": password,
        "options": {"email_redirect_to": email_redirect_to},
    })


def start_google_oauth(redirect_to, query_params=None):
    provider_query_params = {"prompt": "select_account"}
    if query_params:
        provider_query_params.update(query_params)
    provider_query_params["prompt"] = "select_account"
    return _auth_client().auth.sign_in_with_oauth({
        "provider": "google",
        "options": {
            "redirect_to": redirect_to,
            "query_params": provider_query_params,
        },
    })


def exchange_oauth_code(code, code_verifier=None):
    verifier = code_verifier or session.get("pkce_code_verifier")
    if not verifier:
        raise ValueError(
            "The OAuth code verifier is missing from this browser session."
        )
    response = _auth_client().auth.exchange_code_for_session({
        "auth_code": code,
        "code_verifier": verifier,
    })
    session.pop("pkce_code_verifier", None)
    return response


def verify_email_token(token_hash, token_type="email"):
    return _auth_client().auth.verify_otp({
        "token_hash": token_hash,
        "type": token_type,
    })


def _token_cipher():
    secret = (
        os.environ.get("NOTEVAULT_SECRET_KEY")
        or os.environ.get("SECRET_KEY")
        or "notevault-static-secret"
    )
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def _session_value(auth_session, key):
    if isinstance(auth_session, dict):
        return auth_session.get(key)
    return getattr(auth_session, key, None)


def store_auth_session(user_id, auth_session):
    access_token = _session_value(auth_session, "access_token")
    refresh_token = _session_value(auth_session, "refresh_token")
    if not access_token or not refresh_token:
        raise ValueError("Supabase did not return valid session tokens.")
    expired_before = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)
    SupabaseAuthSession.query.filter(
        SupabaseAuthSession.created_at < expired_before
    ).delete(synchronize_session=False)
    session_id = secrets.token_urlsafe(32)
    cipher = _token_cipher()
    expires_at = _session_value(auth_session, "expires_at")
    record = SupabaseAuthSession(
        session_id=session_id,
        supabase_user_id=str(user_id),
        access_token_encrypted=cipher.encrypt(access_token.encode("utf-8")).decode("ascii"),
        refresh_token_encrypted=cipher.encrypt(refresh_token.encode("utf-8")).decode("ascii"),
        expires_at=int(expires_at) if expires_at else None,
    )
    db.session.add(record)
    db.session.commit()
    return session_id


def get_auth_access_token(session_id):
    record = db.session.get(SupabaseAuthSession, session_id)
    if not record:
        raise ValueError("The stored Supabase auth record was not found.")

    cipher = _token_cipher()
    refresh_token = cipher.decrypt(
        record.refresh_token_encrypted.encode("ascii")
    ).decode("utf-8")
    access_token = cipher.decrypt(
        record.access_token_encrypted.encode("ascii")
    ).decode("utf-8")
    if record.expires_at and record.expires_at <= int(time.time()) + 60:
        refreshed = _auth_client().auth.refresh_session(refresh_token)
        auth_session = getattr(refreshed, "session", None)
        if not auth_session:
            raise ValueError("Supabase did not return a refreshed auth session.")
        access_token = _session_value(auth_session, "access_token")
        refresh_token = _session_value(auth_session, "refresh_token")
        if not access_token or not refresh_token:
            raise ValueError("Supabase did not refresh the sign-in session.")
        record.access_token_encrypted = cipher.encrypt(
            access_token.encode("utf-8")
        ).decode("ascii")
        record.refresh_token_encrypted = cipher.encrypt(
            refresh_token.encode("utf-8")
        ).decode("ascii")
        expires_at = _session_value(auth_session, "expires_at")
        record.expires_at = int(expires_at) if expires_at else None
        db.session.commit()
    return access_token


def delete_auth_session(session_id):
    if not session_id:
        return
    record = db.session.get(SupabaseAuthSession, session_id)
    if record:
        db.session.delete(record)
        db.session.commit()


def _authenticated_profile_client(access_token):
    if not access_token:
        raise ValueError("An authenticated Supabase session is required.")
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions

    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
    )
    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Supabase profile access is not configured. Set SUPABASE_URL and "
            "SUPABASE_KEY."
        )
    client = create_client(
        supabase_url,
        supabase_key,
        options=SyncClientOptions(persist_session=False),
    )
    client.postgrest.auth(access_token)
    return client


@lru_cache(maxsize=1)
def _profile_admin_client():
    supabase_url = os.getenv("SUPABASE_URL")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        return None
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions

    return create_client(
        supabase_url,
        service_key,
        options=SyncClientOptions(persist_session=False),
    )


def _find_profile(client, user_id):
    response = (
        client.table(USER_PROFILES_TABLE)
        .select("*")
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    return rows[0] if rows else None


def _find_profile_by_email(client, email):
    response = (
        client.table(USER_PROFILES_TABLE)
        .select("*")
        .eq("email", str(email).strip().lower())
        .limit(1)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    return rows[0] if rows else None


def get_user_profile(user_id, access_token, email=None):
    admin_client = _profile_admin_client()
    if admin_client:
        profile = _find_profile(admin_client, user_id)
        if profile or not email:
            return profile
        return _find_profile_by_email(admin_client, email)
    client = (
        _authenticated_profile_client(access_token)
        if access_token
        else _profile_write_client()
    )
    profile = _find_profile(client, user_id)
    if profile or not email:
        return profile
    return _find_profile_by_email(client, email)


def get_user_from_access_token(access_token):
    return _auth_client().auth.get_user(access_token)


def _profile_write_client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
    )
    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Supabase profile writing requires SUPABASE_URL and a Supabase key."
        )
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions

    return create_client(
        supabase_url,
        supabase_key,
        options=SyncClientOptions(persist_session=False),
    )


def save_user_profile(profile, access_token):
    profile_payload = dict(profile)
    profile_payload["academic_year"] = academic_year_for_semester(
        profile_payload.get("semester")
    )
    if profile_payload.get("section") not in SECTION_OPTIONS:
        raise ValueError("Choose a valid section.")
    if access_token:
        client = _authenticated_profile_client(access_token)
    else:
        client = _profile_write_client()
    return (
        client.table(USER_PROFILES_TABLE)
        .upsert(profile_payload, on_conflict="user_id")
        .execute()
    )
