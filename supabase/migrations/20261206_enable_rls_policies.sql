alter table if exists public.user_profiles enable row level security;
alter table if exists public.notes enable row level security;
alter table if exists public.community_posts enable row level security;
alter table if exists public.community_replies enable row level security;
alter table if exists public.note_requests enable row level security;
alter table if exists public.activity_logs enable row level security;
alter table if exists public.note_activity_logs enable row level security;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'user_profiles'
          and column_name = 'user_id'
    ) then
        execute 'drop policy if exists "Users can delete their own profile" on public.user_profiles';
        execute $policy$
            create policy "Users can delete their own profile"
            on public.user_profiles for delete to authenticated
            using (auth.uid() = user_id)
        $policy$;
        execute 'grant delete on public.user_profiles to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'notes'
          and column_name = 'user_id'
    ) then
        execute 'drop policy if exists "Authenticated users can read notes" on public.notes';
        execute 'drop policy if exists "Users can insert their own notes" on public.notes';
        execute 'drop policy if exists "Users can update their own notes" on public.notes';
        execute 'drop policy if exists "Users can delete their own notes" on public.notes';
        execute $policy$
            create policy "Authenticated users can read notes"
            on public.notes for select to authenticated using (true)
        $policy$;
        execute $policy$
            create policy "Users can insert their own notes"
            on public.notes for insert to authenticated
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can update their own notes"
            on public.notes for update to authenticated
            using (user_id::text = auth.uid()::text)
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can delete their own notes"
            on public.notes for delete to authenticated
            using (user_id::text = auth.uid()::text)
        $policy$;
        execute 'grant select, insert, update, delete on public.notes to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'community_posts'
          and column_name = 'user_id'
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'community_posts'
          and column_name = 'branch'
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'user_profiles'
          and column_name in ('user_id', 'branch')
        group by table_schema, table_name
        having count(distinct column_name) = 2
    ) then
        execute 'drop policy if exists "Users can read their branch community posts" on public.community_posts';
        execute 'drop policy if exists "Users can create branch community posts" on public.community_posts';
        execute 'drop policy if exists "Users can update their own community posts" on public.community_posts';
        execute 'drop policy if exists "Users can delete their own community posts" on public.community_posts';
        execute $policy$
            create policy "Users can read their branch community posts"
            on public.community_posts for select to authenticated
            using (
                exists (
                    select 1
                    from public.user_profiles as profile
                    where profile.user_id = auth.uid()
                      and profile.branch = community_posts.branch
                )
            )
        $policy$;
        execute $policy$
            create policy "Users can create branch community posts"
            on public.community_posts for insert to authenticated
            with check (
                user_id::text = auth.uid()::text
                and exists (
                    select 1
                    from public.user_profiles as profile
                    where profile.user_id = auth.uid()
                      and profile.branch = community_posts.branch
                )
            )
        $policy$;
        execute $policy$
            create policy "Users can update their own community posts"
            on public.community_posts for update to authenticated
            using (
                user_id::text = auth.uid()::text
                and exists (
                    select 1
                    from public.user_profiles as profile
                    where profile.user_id = auth.uid()
                      and profile.branch = community_posts.branch
                )
            )
            with check (
                user_id::text = auth.uid()::text
                and exists (
                    select 1
                    from public.user_profiles as profile
                    where profile.user_id = auth.uid()
                      and profile.branch = community_posts.branch
                )
            )
        $policy$;
        execute $policy$
            create policy "Users can delete their own community posts"
            on public.community_posts for delete to authenticated
            using (
                user_id::text = auth.uid()::text
                and exists (
                    select 1
                    from public.user_profiles as profile
                    where profile.user_id = auth.uid()
                      and profile.branch = community_posts.branch
                )
            )
        $policy$;
        execute 'grant select, insert, update, delete on public.community_posts to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'community_replies'
          and column_name in ('post_id', 'user_id')
        group by table_schema, table_name
        having count(distinct column_name) = 2
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'community_posts'
          and column_name in ('id', 'branch')
        group by table_schema, table_name
        having count(distinct column_name) = 2
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'user_profiles'
          and column_name in ('user_id', 'branch')
        group by table_schema, table_name
        having count(distinct column_name) = 2
    ) then
        execute 'drop policy if exists "Users can read replies in their branch" on public.community_replies';
        execute 'drop policy if exists "Users can create replies in their branch" on public.community_replies';
        execute $policy$
            create policy "Users can read replies in their branch"
            on public.community_replies for select to authenticated
            using (
                exists (
                    select 1
                    from public.community_posts as post
                    join public.user_profiles as profile
                      on profile.user_id = auth.uid()
                     and profile.branch = post.branch
                    where post.id = community_replies.post_id
                )
            )
        $policy$;
        execute $policy$
            create policy "Users can create replies in their branch"
            on public.community_replies for insert to authenticated
            with check (
                user_id::text = auth.uid()::text
                and exists (
                    select 1
                    from public.community_posts as post
                    join public.user_profiles as profile
                      on profile.user_id = auth.uid()
                     and profile.branch = post.branch
                    where post.id = community_replies.post_id
                )
            )
        $policy$;
        execute 'grant select, insert on public.community_replies to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'note_requests'
          and column_name = 'user_id'
    ) then
        execute 'drop policy if exists "Users can read their own note requests" on public.note_requests';
        execute 'drop policy if exists "Users can create their own note requests" on public.note_requests';
        execute 'drop policy if exists "Users can update their own note requests" on public.note_requests';
        execute 'drop policy if exists "Users can delete their own note requests" on public.note_requests';
        execute $policy$
            create policy "Users can read their own note requests"
            on public.note_requests for select to authenticated
            using (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can create their own note requests"
            on public.note_requests for insert to authenticated
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can update their own note requests"
            on public.note_requests for update to authenticated
            using (user_id::text = auth.uid()::text)
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can delete their own note requests"
            on public.note_requests for delete to authenticated
            using (user_id::text = auth.uid()::text)
        $policy$;
        execute 'grant select, insert, update, delete on public.note_requests to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'activity_logs'
          and column_name = 'user_id'
    ) then
        execute 'drop policy if exists "Users can read their own activity logs" on public.activity_logs';
        execute 'drop policy if exists "Users can insert their own activity logs" on public.activity_logs';
        execute $policy$
            create policy "Users can read their own activity logs"
            on public.activity_logs for select to authenticated
            using (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can insert their own activity logs"
            on public.activity_logs for insert to authenticated
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute 'grant select, insert on public.activity_logs to authenticated';
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'note_activity_logs'
          and column_name = 'user_id'
    ) then
        execute 'drop policy if exists "Users can read their own note activity logs" on public.note_activity_logs';
        execute 'drop policy if exists "Users can insert their own note activity logs" on public.note_activity_logs';
        execute $policy$
            create policy "Users can read their own note activity logs"
            on public.note_activity_logs for select to authenticated
            using (user_id::text = auth.uid()::text)
        $policy$;
        execute $policy$
            create policy "Users can insert their own note activity logs"
            on public.note_activity_logs for insert to authenticated
            with check (user_id::text = auth.uid()::text)
        $policy$;
        execute 'grant select, insert on public.note_activity_logs to authenticated';
    end if;
end
$$;
