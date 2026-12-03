alter table public.note_ai_cache
    add column if not exists note_id bigint,
    add column if not exists title text not null default '',
    add column if not exists content_type text not null default 'application/pdf',
    add column if not exists is_active boolean not null default true;

create unique index if not exists ix_note_ai_cache_note_id
    on public.note_ai_cache (note_id)
    where note_id is not null;
create index if not exists ix_note_ai_cache_file_hash
    on public.note_ai_cache (file_hash);
create index if not exists ix_note_ai_cache_active_uploaders
    on public.note_ai_cache (is_active, uploader_email);

grant select, insert, update, delete on public.note_ai_cache to service_role;
