CREATE TABLE IF NOT EXISTS public.note_flashcard_fallback_cache (
    note_id bigint NOT NULL,
    user_id text NOT NULL,
    flashcards_json jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (note_id, user_id)
);

ALTER TABLE public.note_flashcard_fallback_cache ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE
    ON public.note_flashcard_fallback_cache TO service_role;
