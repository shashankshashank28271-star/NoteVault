drop index if exists public.ix_note_ai_cache_note_id;

create unique index ix_note_ai_cache_note_id
    on public.note_ai_cache (note_id);
