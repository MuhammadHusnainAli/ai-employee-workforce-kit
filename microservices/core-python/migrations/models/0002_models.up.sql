-- models_db: the models employees may think with, and what is safe to show about each.
--
-- Keys and tokens are not here: the Model Gateway stores them, encrypted, in its own database.
-- The catalog is installation-wide like the gateway it describes (one gateway serves the cell),
-- so this table has no tenant_id and no RLS; only a person changes it, through ModelService.
-- Production gives each tenant its own gateway team and keys (Phase 10).

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'wfk_app') THEN
        CREATE ROLE wfk_app NOLOGIN;
    END IF;
END
$$;

CREATE TABLE models (
    name           text        PRIMARY KEY CHECK (name ~ '^[a-z][a-z0-9._-]{1,62}$'),
    provider       text        NOT NULL
                   CHECK (provider IN ('anthropic', 'anthropic_token', 'azure_ai_foundry',
                                       'azure_openai', 'openai')),
    provider_model text        NOT NULL CHECK (length(provider_model) BETWEEN 1 AND 200),
    api_base       text        NOT NULL DEFAULT '' CHECK (length(api_base) <= 500),
    api_version    text        NOT NULL DEFAULT '',
    key_hint       text        NOT NULL CHECK (length(key_hint) <= 4),   -- last 4 characters only
    added_by       text        NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, DELETE ON models TO wfk_app;
GRANT SELECT, INSERT, UPDATE ON outbox, inbox TO wfk_app;
GRANT USAGE ON SEQUENCE outbox_seq_seq TO wfk_app;
