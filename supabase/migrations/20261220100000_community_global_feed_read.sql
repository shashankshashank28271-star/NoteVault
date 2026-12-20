alter table if exists public.community_posts enable row level security;
alter table if exists public.community_replies enable row level security;

do $$
begin
    if to_regclass('public.community_posts') is not null then
        execute 'drop policy if exists "Users can read their branch community posts" on public.community_posts';
        execute 'drop policy if exists "Authenticated users can read all community posts" on public.community_posts';
        execute $policy$
            create policy "Authenticated users can read all community posts"
            on public.community_posts for select to authenticated
            using (true)
        $policy$;
        execute 'grant select on public.community_posts to authenticated';
    end if;

    if to_regclass('public.community_replies') is not null then
        execute 'drop policy if exists "Users can read replies in their branch" on public.community_replies';
        execute 'drop policy if exists "Authenticated users can read all community replies" on public.community_replies';
        execute $policy$
            create policy "Authenticated users can read all community replies"
            on public.community_replies for select to authenticated
            using (true)
        $policy$;
        execute 'grant select on public.community_replies to authenticated';
    end if;
end
$$;
