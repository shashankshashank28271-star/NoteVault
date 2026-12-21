# Supabase authentication and profile helpers for NoteVault accounts.
# Changes here can affect sign-in, registration, email verification, and profiles.

import base64
import hashlib
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import UUID

from flask import session

from models import SupabaseAuthSession, db


# CONTROLS: Stores the user profiles table value for this module.
USER_PROFILES_TABLE = "user_profiles"
# CONTROLS: Stores the user profile columns value for this module.
USER_PROFILE_COLUMNS = (
    "user_id,email,full_name,branch,semester,academic_year,section,"
    "onboarding_completed,avatar_url,role,designation,gender,"
    "teacher_status,is_verified,verified_by"
)
PREVIOUS_USER_PROFILE_COLUMNS = (
    "user_id,email,full_name,branch,semester,academic_year,section,"
    "onboarding_completed,avatar_url,role,designation,gender"
)
ROLE_USER_PROFILE_COLUMNS = (
    "user_id,email,full_name,branch,semester,academic_year,section,"
    "onboarding_completed,avatar_url,role,designation"
)
LEGACY_USER_PROFILE_COLUMNS = (
    "user_id,email,full_name,branch,semester,academic_year,section,"
    "onboarding_completed,avatar_url"
)
ACTIVE_SESSION_COLUMNS = (
    "user_id,active_session_token,active_device_info,last_login_at"
)
_ACTIVE_SESSION_SCHEMA_WARNING_LOGGED = False
# CONTROLS: Stores the section options value for this module.
SECTION_OPTIONS = ("Section A", "Section B", "Section C", "Section D")
# CONTROLS: Stores the semester academic year value for this module.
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


# CONTROLS: Handles academic year for semester for the current NoteVault workflow.
def academic_year_for_semester(semester):
    # CONTROLS: Stores the match value for the academic year for semester workflow.
    match = re.fullmatch(
        r"(?:SEM(?:ESTER)?\s*)?([1-8])",
        str(semester or "").strip(),
        re.IGNORECASE,
    )
    if not match:
        raise ValueError("Choose a valid semester to determine the academic year.")
    return SEMESTER_ACADEMIC_YEAR[int(match.group(1))]


# CONTROLS: Handles supabase credentials for the current NoteVault workflow.
def _supabase_credentials():
    # CONTROLS: Stores the supabase url value for the supabase credentials workflow.
    supabase_url = os.getenv("SUPABASE_URL")
    # CONTROLS: Stores the supabase key value for the supabase credentials workflow.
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
# CONTROLS: Handles auth client for the current NoteVault workflow.
def _auth_client():
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions, SyncSupportedStorage

    # CONTROLS: Defines the FlaskPkceStorage class used by NoteVault.
    class FlaskPkceStorage(SyncSupportedStorage):
        # CONTROLS: Returns item for the current NoteVault workflow.
        def get_item(self, key):
            if not key.endswith("-code-verifier"):
                return None
            return session.get("pkce_code_verifier")

        # CONTROLS: Sets item for the current NoteVault workflow.
        def set_item(self, key, value):
            if key.endswith("-code-verifier"):
                # CONTROLS: Stores the pkce code verifier value for the set item workflow.
                session["pkce_code_verifier"] = value

        # CONTROLS: Removes item for the current NoteVault workflow.
        def remove_item(self, key):
            if key.endswith("-code-verifier"):
                session.pop("pkce_code_verifier", None)


    # CONTROLS: Stores the values for the supabase url value, the supabase key value for the auth client workflow.
    supabase_url, supabase_key = _supabase_credentials()
    # CONTROLS: Stores the options value for the auth client workflow.
    options = SyncClientOptions(persist_session=False)
    # CONTROLS: Stores the storage value for the auth client workflow.
    options.storage = FlaskPkceStorage()
    return create_client(supabase_url, supabase_key, options=options)


# CONTROLS: Signs the student in with a Supabase email and password.
def sign_in_with_password(email, password):
    return _auth_client().auth.sign_in_with_password(
        {"email": email, "password": password}
    )


# CONTROLS: Creates a Supabase account and sends its verification email.
def sign_up_with_password(
    email,
    password,
    email_redirect_to,
    role="student",
    profile_metadata=None,
):
    requested_teacher = str(role).strip().lower() == "teacher"
    user_metadata = dict(profile_metadata or {})
    user_metadata["role"] = "student"
    user_metadata["requested_role"] = "teacher" if requested_teacher else "student"
    user_metadata["teacher_status"] = (
        "pending" if requested_teacher else "not_requested"
    )
    return _auth_client().auth.sign_up({
        "email": email,
        "password": password,
        "options": {
            "email_redirect_to": email_redirect_to,
            "data": user_metadata,
        },
    })



# CONTROLS: Starts Google sign-in through Supabase authentication.
def start_google_oauth(redirect_to, query_params=None):
    # CONTROLS: Stores the provider query params value for the start google oauth workflow.
    provider_query_params = {"prompt": "select_account"}
    if query_params:
        provider_query_params.update(query_params)
    # CONTROLS: Stores the prompt value for the start google oauth workflow.
    provider_query_params["prompt"] = "select_account"
    return _auth_client().auth.sign_in_with_oauth({
        "provider": "google",
        "options": {
            "redirect_to": redirect_to,
            "query_params": provider_query_params,
        },
    })



# CONTROLS: Exchanges the sign-in callback code for a Supabase session.
def exchange_oauth_code(code, code_verifier=None):
    # CONTROLS: Stores the verifier value for the exchange oauth code workflow.
    verifier = code_verifier or session.get("pkce_code_verifier")
    if not verifier:
        raise ValueError(
            "The OAuth code verifier is missing from this browser session."
        )
    # CONTROLS: Stores the response value for the exchange oauth code workflow.
    response = _auth_client().auth.exchange_code_for_session({
        "auth_code": code,
        "code_verifier": verifier,
    })
    session.pop("pkce_code_verifier", None)
    return response



# CONTROLS: Confirms an account email using its Supabase verification token.
def verify_email_token(token_hash, token_type="email"):
    return _auth_client().auth.verify_otp({
        "token_hash": token_hash,
        "type": token_type,
    })


# CONTROLS: Handles token cipher for the current NoteVault workflow.
def _token_cipher():
    from cryptography.fernet import Fernet

    # CONTROLS: Stores the secret value for the token cipher workflow.
    secret = (
        os.environ.get("NOTEVAULT_SECRET_KEY")
        or os.environ.get("SECRET_KEY")
        or "notevault-static-secret"
    )
    # CONTROLS: Stores the key value for the token cipher workflow.
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


# CONTROLS: Handles session value for the current NoteVault workflow.
def _session_value(auth_session, key):
    if isinstance(auth_session, dict):
        return auth_session.get(key)
    return getattr(auth_session, key, None)



# CONTROLS: Handles store auth session for the current NoteVault workflow.
def store_auth_session(user_id, auth_session):
    # CONTROLS: Stores the access token value for the store auth session workflow.
    access_token = _session_value(auth_session, "access_token")
    # CONTROLS: Stores the refresh token value for the store auth session workflow.
    refresh_token = _session_value(auth_session, "refresh_token")
    if not access_token or not refresh_token:
        raise ValueError("Supabase did not return valid session tokens.")
    # CONTROLS: Stores the expired before value for the store auth session workflow.
    expired_before = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)
    SupabaseAuthSession.query.filter(
        SupabaseAuthSession.created_at < expired_before
    ).delete(synchronize_session=False)
    # CONTROLS: Stores the session id value for the store auth session workflow.
    session_id = secrets.token_urlsafe(32)
    # CONTROLS: Stores the cipher value for the store auth session workflow.
    cipher = _token_cipher()
    # CONTROLS: Stores the expires at value for the store auth session workflow.
    expires_at = _session_value(auth_session, "expires_at")
    # CONTROLS: Stores the record value for the store auth session workflow.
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



# CONTROLS: Returns auth access token for the current NoteVault workflow.
def get_auth_access_token(session_id):
    # CONTROLS: Stores the record value for the get auth access token workflow.
    record = db.session.get(SupabaseAuthSession, session_id)
    if not record:
        raise ValueError("The stored Supabase auth record was not found.")

    # CONTROLS: Stores the cipher value for the get auth access token workflow.
    cipher = _token_cipher()
    # CONTROLS: Stores the refresh token value for the get auth access token workflow.
    refresh_token = cipher.decrypt(
        record.refresh_token_encrypted.encode("ascii")
    ).decode("utf-8")
    # CONTROLS: Stores the access token value for the get auth access token workflow.
    access_token = cipher.decrypt(
        record.access_token_encrypted.encode("ascii")
    ).decode("utf-8")
    if record.expires_at and record.expires_at <= int(time.time()) + 60:
        # CONTROLS: Stores the refreshed value for the get auth access token workflow.
        refreshed = _auth_client().auth.refresh_session(refresh_token)
        # CONTROLS: Stores the auth session value for the get auth access token workflow.
        auth_session = getattr(refreshed, "session", None)
        if not auth_session:
            raise ValueError("Supabase did not return a refreshed auth session.")
        # CONTROLS: Stores the access token value for the get auth access token workflow.
        access_token = _session_value(auth_session, "access_token")
        # CONTROLS: Stores the refresh token value for the get auth access token workflow.
        refresh_token = _session_value(auth_session, "refresh_token")
        if not access_token or not refresh_token:
            raise ValueError("Supabase did not refresh the sign-in session.")
        # CONTROLS: Stores the access token encrypted value for the get auth access token workflow.
        record.access_token_encrypted = cipher.encrypt(
            access_token.encode("utf-8")
        ).decode("ascii")
        # CONTROLS: Stores the refresh token encrypted value for the get auth access token workflow.
        record.refresh_token_encrypted = cipher.encrypt(
            refresh_token.encode("utf-8")
        ).decode("ascii")
        # CONTROLS: Stores the expires at value for the get auth access token workflow.
        expires_at = _session_value(auth_session, "expires_at")
        # CONTROLS: Stores the expires at value for the get auth access token workflow.
        record.expires_at = int(expires_at) if expires_at else None
        db.session.commit()
    return access_token


# CONTROLS: Deletes auth session for the current NoteVault workflow.
def delete_auth_session(session_id):
    if not session_id:
        return
    # CONTROLS: Stores the record value for the delete auth session workflow.
    record = db.session.get(SupabaseAuthSession, session_id)
    if record:
        db.session.delete(record)
        db.session.commit()



@lru_cache(maxsize=4)
# CONTROLS: Handles cached profile admin client for the current NoteVault workflow.
def _cached_profile_admin_client(supabase_url, service_key):
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions

    return create_client(
        supabase_url,
        service_key,
        options=SyncClientOptions(persist_session=False),
    )



# CONTROLS: Handles profile admin client for the current NoteVault workflow.
def _profile_admin_client():
    # CONTROLS: Stores the supabase url value for the profile admin client workflow.
    supabase_url = os.getenv("SUPABASE_URL")
    # CONTROLS: Stores the service key value for the profile admin client workflow.
    service_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_KEY")
    )
    if not supabase_url or not service_key:
        raise RuntimeError(
            "Supabase profile access is not configured. Set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY or SUPABASE_KEY."
        )
    return _cached_profile_admin_client(supabase_url, service_key)


# CONTROLS: Finds profile for the current NoteVault workflow.
def _find_profile(client, user_id):
    # CONTROLS: Stores the response value for the find profile workflow.
    try:
        response = (
            client.table(USER_PROFILES_TABLE)
            .select(USER_PROFILE_COLUMNS)
            .eq("user_id", str(user_id))
            .limit(1)
            .execute()
        )
    except Exception as error:
        if not _is_missing_profile_columns(error):
            raise
        response = _find_profile_with_legacy_columns(
            client,
            "user_id",
            str(user_id),
            error,
        )
    # CONTROLS: Stores the rows value for the find profile workflow.
    rows = getattr(response, "data", None) or []
    return rows[0] if rows else None



# CONTROLS: Finds profile by email for the current NoteVault workflow.
def _find_profile_by_email(client, email):
    # CONTROLS: Stores the normalized email value for the find profile by email workflow.
    normalized_email = str(email or "").strip().lower()
    # CONTROLS: Stores the escaped email value for the find profile by email workflow.
    escaped_email = (
        normalized_email.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
    # CONTROLS: Stores the response value for the find profile by email workflow.
    try:
        response = (
            client.table(USER_PROFILES_TABLE)
            .select(USER_PROFILE_COLUMNS)
            .ilike("email", escaped_email)
            .limit(1)
            .execute()
        )
    except Exception as error:
        if not _is_missing_profile_columns(error):
            raise
        response = _find_profile_with_legacy_columns(
            client,
            "email",
            escaped_email,
            error,
            email_lookup=True,
        )
    # CONTROLS: Stores the rows value for the find profile by email workflow.
    rows = getattr(response, "data", None) or []
    return rows[0] if rows else None


def _is_missing_profile_columns(error):
    message = str(error).casefold()
    return (
        any(column in message for column in (
            "role", "designation", "gender", "teacher_status",
            "is_verified", "verified_by",
        ))
        and any(marker in message for marker in (
            "does not exist", "schema cache", "could not find", "unknown column"
        ))
    )


def _is_missing_profile_role_columns(error):
    message = str(error).casefold()
    return (
        any(column in message for column in ("role", "designation"))
        and any(marker in message for marker in (
            "does not exist", "schema cache", "could not find", "unknown column"
        ))
    )


def _is_missing_profile_role_column(error):
    message = str(error).casefold()
    return "role" in message and any(
        marker in message
        for marker in (
            "does not exist",
            "schema cache",
            "could not find",
            "unknown column",
        )
    )


def _find_profile_with_legacy_columns(
    client,
    lookup_column,
    lookup_value,
    original_error,
    email_lookup=False,
):
    def execute_lookup(selected_columns):
        query = client.table(USER_PROFILES_TABLE).select(selected_columns)
        query = (
            query.ilike(lookup_column, lookup_value)
            if email_lookup
            else query.eq(lookup_column, lookup_value)
        )
        return query.limit(1).execute()

    last_error = original_error
    candidates = (
        PREVIOUS_USER_PROFILE_COLUMNS,
        ROLE_USER_PROFILE_COLUMNS,
        LEGACY_USER_PROFILE_COLUMNS,
    )
    for columns in candidates:
        try:
            return execute_lookup(columns)
        except Exception as error:
            if not _is_missing_profile_columns(error):
                raise
            last_error = error
    raise last_error



# CONTROLS: Handles profile is complete for the current NoteVault workflow.
def _profile_is_complete(profile):
    if not profile:
        return False
    teacher_status = str(profile.get("teacher_status") or "").strip().lower()
    role = str(profile.get("role") or "student").strip().lower()
    if role == "admin" or (role == "teacher" and teacher_status == "approved"):
        return bool(str(profile.get("full_name") or "").strip())
    if teacher_status in {"pending", "rejected"}:
        return bool(
            profile.get("onboarding_completed")
            and str(profile.get("full_name") or "").strip()
            and str(profile.get("semester") or "").strip()
        )
    return bool(
        profile
        and str(profile.get("branch") or "").strip()
        and str(profile.get("semester") or "").strip()
    )


# CONTROLS: Loads the student academic profile from Supabase.
def get_user_profile(user_id, email=None):
    # CONTROLS: Stores the client value for the get user profile workflow.
    client = _profile_admin_client()
    # CONTROLS: Stores the user profile value for the get user profile workflow.
    try:
        UUID(str(user_id))
    except (TypeError, ValueError, AttributeError):
        user_profile = None
    else:
        user_profile = _find_profile(client, user_id)
    # CONTROLS: Stores the email profile value for the get user profile workflow.
    email_profile = _find_profile_by_email(client, email) if email else None

    if (
        user_profile
        and email_profile
        and str(user_profile.get("user_id")) == str(email_profile.get("user_id"))
    ):
        return user_profile
    if _profile_is_complete(user_profile):
        return user_profile
    if _profile_is_complete(email_profile):
        return email_profile
    return user_profile or email_profile


def _is_missing_active_session_columns(error):
    message = str(error).casefold()
    has_column_name = any(
        column in message
        for column in (
            "active_session_token",
            "active_device_info",
            "last_login_at",
        )
    )
    return has_column_name and any(
        marker in message
        for marker in (
            "does not exist",
            "schema cache",
            "could not find",
            "unknown column",
        )
    )


def _warn_missing_active_session_columns():
    global _ACTIVE_SESSION_SCHEMA_WARNING_LOGGED
    if _ACTIVE_SESSION_SCHEMA_WARNING_LOGGED:
        return
    logging.getLogger(__name__).warning(
        "Single-device session columns are unavailable; session locking is disabled "
        "until the Supabase migration is applied."
    )
    _ACTIVE_SESSION_SCHEMA_WARNING_LOGGED = True


def get_active_session_info(user_id):
    try:
        UUID(str(user_id))
    except (TypeError, ValueError, AttributeError):
        return None

    try:
        response = (
            _profile_admin_client()
            .table(USER_PROFILES_TABLE)
            .select(ACTIVE_SESSION_COLUMNS)
            .eq("user_id", str(user_id))
            .limit(1)
            .execute()
        )
    except Exception as error:
        if _is_missing_active_session_columns(error):
            _warn_missing_active_session_columns()
            return None
        raise
    rows = getattr(response, "data", None) or []
    return rows[0] if rows else None


def store_active_session(user_id, token, device_info, last_login_at):
    try:
        UUID(str(user_id))
    except (TypeError, ValueError, AttributeError):
        return False

    try:
        response = (
            _profile_admin_client()
            .table(USER_PROFILES_TABLE)
            .update({
                "active_session_token": token,
                "active_device_info": device_info,
                "last_login_at": last_login_at,
            })
            .eq("user_id", str(user_id))
            .select("user_id")
            .execute()
        )
    except Exception as error:
        if _is_missing_active_session_columns(error):
            _warn_missing_active_session_columns()
            return False
        raise
    return bool(getattr(response, "data", None))


def clear_active_session(user_id, expected_token):
    try:
        UUID(str(user_id))
    except (TypeError, ValueError, AttributeError):
        return False
    if not expected_token:
        return False

    try:
        response = (
            _profile_admin_client()
            .table(USER_PROFILES_TABLE)
            .update({
                "active_session_token": None,
                "active_device_info": None,
            })
            .eq("user_id", str(user_id))
            .eq("active_session_token", expected_token)
            .select("user_id")
            .execute()
        )
    except Exception as error:
        if _is_missing_active_session_columns(error):
            _warn_missing_active_session_columns()
            return False
        raise
    return bool(getattr(response, "data", None))


def delete_supabase_user(user_id):
    try:
        UUID(str(user_id))
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("A valid Supabase account ID is required.") from error
    return _profile_admin_client().auth.admin.delete_user(str(user_id))


# CONTROLS: Saves the dashboard avatar URL on a Supabase user profile.
def update_user_avatar(user_id, avatar_url):
    return (
        _profile_admin_client()
        .table(USER_PROFILES_TABLE)
        .update({"avatar_url": avatar_url})
        .eq("user_id", str(user_id))
        .execute()
    )


# CONTROLS: Finds the local account associated with a Supabase access token.
def get_user_from_access_token(access_token):
    return _auth_client().auth.get_user(access_token)


# CONTROLS: Handles write existing profile for the current NoteVault workflow.
def _write_existing_profile(client, profile_payload, user_profile, email_profile):
    # CONTROLS: Stores the student account identifier for the write existing profile workflow.
    user_id = profile_payload["user_id"]
    # CONTROLS: Stores the user profile id value for the write existing profile workflow.
    user_profile_id = str(user_profile.get("user_id")) if user_profile else None
    # CONTROLS: Stores the email profile id value for the write existing profile workflow.
    email_profile_id = str(email_profile.get("user_id")) if email_profile else None

    if user_profile and email_profile and user_profile_id != email_profile_id:
        # CONTROLS: Stores the table value for the write existing profile workflow.
        table = client.table(USER_PROFILES_TABLE)
        table.delete().eq("user_id", email_profile_id).execute()
        try:
            return (
                client.table(USER_PROFILES_TABLE)
                .update(profile_payload)
                .eq("user_id", user_id)
                .execute()
            )
        except Exception:
            try:
                (
                    client.table(USER_PROFILES_TABLE)
                    .upsert(email_profile, on_conflict="user_id")
                    .execute()
                )
            except Exception as restore_error:
                raise RuntimeError(
                    "The existing email profile could not be restored after "
                    "the profile update failed."
                ) from restore_error
            raise


    if user_profile:
        return (
            client.table(USER_PROFILES_TABLE)
            .update(profile_payload)
            .eq("user_id", user_id)
            .execute()
        )
    if email_profile:
        return (
            client.table(USER_PROFILES_TABLE)
            .update(profile_payload)
            .eq("user_id", email_profile_id)
            .execute()
        )
    return (
        client.table(USER_PROFILES_TABLE)
        .upsert(profile_payload, on_conflict="user_id")
        .execute()
    )


# CONTROLS: Checks whether nique violation is true for the current request.
def _is_unique_violation(error):
    return str(getattr(error, "code", "")) == "23505"


# CONTROLS: Creates or updates the student academic profile in Supabase.
def save_user_profile(
    profile,
    teacher_approved=False,
    preserve_admin=False,
):
    # CONTROLS: Stores the profile payload value for the save user profile workflow.
    profile_payload = dict(profile)
    # CONTROLS: Stores the student account identifier for the save user profile workflow.
    profile_payload["user_id"] = str(profile_payload.get("user_id") or "").strip()
    # CONTROLS: Stores the account email address for the save user profile workflow.
    profile_payload["email"] = str(profile_payload.get("email") or "").strip().lower()
    # CONTROLS: Stores the student display name for the save user profile workflow.
    profile_payload["full_name"] = str(profile_payload.get("full_name") or "").strip()
    # CONTROLS: Stores the branch value for the save user profile workflow.
    profile_payload["branch"] = str(profile_payload.get("branch") or "").strip().upper()
    # CONTROLS: Stores the semester value for the save user profile workflow.
    requested_teacher = (
        str(profile_payload.get("role") or "student").strip().lower()
        == "teacher"
        or str(profile_payload.get("teacher_status") or "").strip().lower()
        == "pending"
    )
    preserve_admin = bool(
        preserve_admin
        and str(profile_payload.get("role") or "").strip().lower() == "admin"
    )
    if preserve_admin:
        profile_payload["role"] = "admin"
        profile_payload["teacher_status"] = "not_requested"
    elif requested_teacher and teacher_approved:
        profile_payload["role"] = "teacher"
        profile_payload["teacher_status"] = "approved"
    elif (
        requested_teacher
        and str(profile_payload.get("teacher_status") or "").strip().lower()
        == "rejected"
    ):
        profile_payload["role"] = "student"
        profile_payload["teacher_status"] = "rejected"
    elif requested_teacher:
        profile_payload["role"] = "student"
        profile_payload["teacher_status"] = "pending"
    else:
        profile_payload["role"] = "student"
        profile_payload["teacher_status"] = "not_requested"
    if preserve_admin:
        profile_payload["is_verified"] = bool(profile_payload.get("is_verified"))
    else:
        profile_payload["is_verified"] = bool(
            teacher_approved and profile_payload["role"] == "teacher"
        )
    profile_payload["designation"] = (
        str(profile_payload.get("designation") or "").strip()[:100] or None
    )
    profile_payload["gender"] = (
        "girl" if str(profile_payload.get("gender") or "boy").strip().lower() == "girl"
        else "boy"
    )
    profile_payload["semester"] = int(profile_payload.get("semester") or 1)
    if (
        not profile_payload["user_id"]
        or not profile_payload["email"]
        or not profile_payload["full_name"]
        or (
            profile_payload["role"] == "student"
            and profile_payload["teacher_status"] == "not_requested"
            and not profile_payload["branch"]
        )
        or not 1 <= profile_payload["semester"] <= 8
    ):
        raise ValueError("A complete user profile is required.")
    # CONTROLS: Stores the academic year value for the save user profile workflow.
    profile_payload["academic_year"] = academic_year_for_semester(
        profile_payload.get("semester")
    )
    if (
        profile_payload["role"] == "student"
        and profile_payload["teacher_status"] == "not_requested"
        and profile_payload.get("section") not in SECTION_OPTIONS
    ):
        raise ValueError("Choose a valid section.")
    if profile_payload["teacher_status"] == "pending":
        profile_payload["section"] = (
            str(profile_payload.get("section") or "").strip() or None
        )
    if not profile_payload["branch"]:
        profile_payload["branch"] = None
    # CONTROLS: Stores the onboarding completed value for the save user profile workflow.
    profile_payload["onboarding_completed"] = True

    # CONTROLS: Stores the client value for the save user profile workflow.
    client = _profile_admin_client()
    # CONTROLS: Stores the user profile value for the save user profile workflow.
    user_profile = _find_profile(client, profile_payload["user_id"])
    # CONTROLS: Stores the email profile value for the save user profile workflow.
    email_profile = _find_profile_by_email(client, profile_payload["email"])
    try:
        return _write_profile_with_compatibility(
            client, profile_payload, user_profile, email_profile
        )
    except Exception as error:
        if not _is_unique_violation(error):
            raise

    # CONTROLS: Stores the user profile value for the save user profile workflow.
    user_profile = _find_profile(client, profile_payload["user_id"])
    # CONTROLS: Stores the email profile value for the save user profile workflow.
    email_profile = _find_profile_by_email(client, profile_payload["email"])
    if not user_profile and not email_profile:
        raise RuntimeError(
            "The profile conflicted with an existing user or email, but no "
            "matching profile could be found."
        )
    return _write_profile_with_compatibility(
        client, profile_payload, user_profile, email_profile
    )


def get_verified_profiles(user_ids):
    """Return verification state keyed by valid Supabase user ID."""
    normalized_ids = set()
    for user_id in user_ids or ():
        try:
            normalized_ids.add(str(UUID(str(user_id))))
        except (TypeError, ValueError, AttributeError):
            continue
    if not normalized_ids:
        return {}
    response = (
        _profile_admin_client().table(USER_PROFILES_TABLE)
        .select("user_id,is_verified,role")
        .in_("user_id", sorted(normalized_ids))
        .execute()
    )
    rows = getattr(response, "data", None)
    if not isinstance(rows, list):
        raise TypeError("Supabase returned invalid user profile rows")
    return {
        str(row.get("user_id")): bool(
            row.get("is_verified")
            and str(row.get("role") or "").strip().lower() == "student"
        )
        for row in rows
        if row.get("user_id")
    }


def list_student_profiles(branch=None, limit=500):
    """List student profiles for the teacher dashboard's verification panel."""
    query = (
        _profile_admin_client().table(USER_PROFILES_TABLE)
        .select("user_id,full_name,branch,semester,section,is_verified")
        .eq("role", "student")
        .order("full_name")
        .limit(max(1, min(int(limit), 1000)))
    )
    if branch:
        query = query.eq("branch", str(branch).strip().upper())
    response = query.execute()
    rows = getattr(response, "data", None)
    if not isinstance(rows, list):
        raise TypeError("Supabase returned invalid student profile rows")
    return rows


def update_user_profile_admin(user_id, updates):
    """Update an account profile through the server-side service-role client."""
    normalized_id = str(UUID(str(user_id)))
    response = (
        _profile_admin_client().table(USER_PROFILES_TABLE)
        .update(dict(updates))
        .eq("user_id", normalized_id)
        .execute()
    )
    rows = getattr(response, "data", None)
    return rows[0] if isinstance(rows, list) and rows else None


def update_auth_user_metadata(user_id, metadata):
    """Synchronize non-authoritative role metadata after a trusted profile change."""
    normalized_id = str(UUID(str(user_id)))
    response = _profile_admin_client().auth.admin.update_user_by_id(
        normalized_id,
        {"user_metadata": dict(metadata)},
    )
    return getattr(response, "user", None) or response


def _write_profile_with_compatibility(
    client,
    profile_payload,
    user_profile,
    email_profile,
):
    try:
        return _write_existing_profile(
            client, profile_payload, user_profile, email_profile
        )
    except Exception as error:
        message = str(error).casefold()
        approval_columns = ("teacher_status", "is_verified", "verified_by")
        if (
            _is_missing_profile_columns(error)
            and any(column in message for column in approval_columns)
        ):
            if (
                str(profile_payload.get("role") or "").strip().lower() == "teacher"
                or str(profile_payload.get("teacher_status") or "").strip().lower()
                in {"pending", "approved", "rejected"}
            ):
                raise RuntimeError(
                    "Teacher approval columns are required to save this account. "
                    "Apply the teacher approval migration and retry."
                ) from error
            for column in approval_columns:
                profile_payload.pop(column, None)
            try:
                return _write_existing_profile(
                    client, profile_payload, user_profile, email_profile
                )
            except Exception as retry_error:
                error = retry_error
        if "gender" in str(error).casefold() and _is_missing_profile_columns(error):
            profile_payload.pop("gender", None)
            logging.getLogger(__name__).warning(
                "The user_profiles gender column is unavailable; saved profile without it."
            )
            try:
                return _write_existing_profile(
                    client, profile_payload, user_profile, email_profile
                )
            except Exception as retry_error:
                if not _is_missing_profile_role_columns(retry_error):
                    raise
                error = retry_error
        if _is_missing_profile_role_columns(error):
            role_column_missing = _is_missing_profile_role_column(error)
            if role_column_missing and profile_payload.get("role") == "teacher":
                raise RuntimeError(
                    "The user_profiles role column is required to save a teacher "
                    "account. Apply the student/teacher roles migration and retry."
                ) from error
            profile_payload.pop("gender", None)
            profile_payload.pop("designation", None)
            if role_column_missing:
                profile_payload.pop("role", None)
                logging.getLogger(__name__).warning(
                    "The user_profiles role column is unavailable; saved the "
                    "student profile using the legacy schema."
                )
            else:
                logging.getLogger(__name__).warning(
                    "The user_profiles designation column is unavailable; saved "
                    "the profile without designation."
                )
            return _write_existing_profile(
                client, profile_payload, user_profile, email_profile
            )
        raise error
