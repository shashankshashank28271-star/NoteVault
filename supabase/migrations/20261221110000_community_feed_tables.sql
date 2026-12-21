create table if not exists public.community_posts (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references auth.users(id) on delete set null,
    branch text not null,
    author_name text,
    author_email text,
    academic_year text,
    content text not null,
    image_url text,
    likes_count integer not null default 0 check (likes_count >= 0),
    created_at timestamptz not null default now()
);

create table if not exists public.community_replies (
    id uuid primary key default gen_random_uuid(),
    post_id uuid not null references public.community_posts(id) on delete cascade,
    user_id uuid references auth.users(id) on delete set null,
    author_name text,
    author_email text,
    academic_year text,
    content text not null,
    created_at timestamptz not null default now()
);

alter table public.community_posts
    add column if not exists branch text,
    add column if not exists author_name text,
    add column if not exists author_email text,
    add column if not exists academic_year text,
    add column if not exists content text not null default '',
    add column if not exists image_url text,
    add column if not exists likes_count integer not null default 0,
    add column if not exists created_at timestamptz not null default now();

alter table public.community_replies
    add column if not exists post_id uuid,
    add column if not exists author_name text,
    add column if not exists author_email text,
    add column if not exists academic_year text,
    add column if not exists content text not null default '',
    add column if not exists created_at timestamptz not null default now();

create index if not exists community_posts_created_at_idx
    on public.community_posts (created_at desc);
create index if not exists community_replies_post_created_at_idx
    on public.community_replies (post_id, created_at);

alter table public.community_posts enable row level security;
alter table public.community_replies enable row level security;

drop policy if exists "Service role can manage community posts"
    on public.community_posts;
create policy "Service role can manage community posts"
    on public.community_posts for all to service_role
    using (true)
    with check (true);

drop policy if exists "Service role can manage community replies"
    on public.community_replies;
create policy "Service role can manage community replies"
    on public.community_replies for all to service_role
    using (true)
    with check (true);

drop policy if exists "Authenticated users can read all community posts"
    on public.community_posts;
create policy "Authenticated users can read all community posts"
    on public.community_posts for select to authenticated
    using (true);

drop policy if exists "Authenticated users can read all community replies"
    on public.community_replies;
create policy "Authenticated users can read all community replies"
    on public.community_replies for select to authenticated
    using (true);

grant select on public.community_posts to authenticated;
grant select on public.community_replies to authenticated;
grant select, insert, update, delete on public.community_posts to service_role;
grant select, insert, update, delete on public.community_replies to service_role;
