create table if not exists public.user_profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    email text not null unique,
    full_name text not null,
    branch text not null,
    semester smallint not null check (semester between 1 and 8),
    academic_year text not null check (
        academic_year in ('1st Year', '2nd Year', '3rd Year', '4th Year')
    ),
    onboarding_completed boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.user_profiles enable row level security;

drop policy if exists "Users can read their own profile" on public.user_profiles;
create policy "Users can read their own profile"
    on public.user_profiles for select to authenticated
    using (auth.uid() = user_id);

drop policy if exists "Users can create their own profile" on public.user_profiles;
create policy "Users can create their own profile"
    on public.user_profiles for insert to authenticated
    with check (auth.uid() = user_id);

drop policy if exists "Users can update their own profile" on public.user_profiles;
create policy "Users can update their own profile"
    on public.user_profiles for update to authenticated
    using (auth.uid() = user_id and onboarding_completed = false)
    with check (auth.uid() = user_id and onboarding_completed = true);

grant select, insert, update on public.user_profiles to authenticated, service_role;
