alter table public.user_profiles
    add column if not exists active_session_token text,
    add column if not exists active_device_info text,
    add column if not exists last_login_at timestamptz;
