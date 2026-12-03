drop policy if exists "Users can update their own profile" on public.user_profiles;
create policy "Users can update their own profile"
    on public.user_profiles for update to authenticated
    using (
        auth.uid() = user_id
        and (onboarding_completed = false or section is null)
    )
    with check (auth.uid() = user_id and onboarding_completed = true);
