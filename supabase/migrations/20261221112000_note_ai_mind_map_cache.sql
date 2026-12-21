ALTER TABLE public.note_ai_cache
    ADD COLUMN IF NOT EXISTS mind_map_json jsonb;
