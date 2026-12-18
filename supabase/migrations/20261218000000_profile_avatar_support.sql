alter table public.user_profiles
    add column if not exists avatar_url text;

insert into storage.buckets (id, name, public)
values ('avatars', 'avatars', true)
on conflict (id) do update
set public = excluded.public;

drop policy if exists "Public can view profile avatars" on storage.objects;
create policy "Public can view profile avatars"
    on storage.objects for select to public
    using (bucket_id = 'avatars');
