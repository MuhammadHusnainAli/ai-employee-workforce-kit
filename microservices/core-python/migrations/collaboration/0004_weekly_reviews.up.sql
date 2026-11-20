-- Weekly reviews: the person asks, every active employee reports on its week, its lead
-- recommends, the co-CEO sums up, and the person records a verdict per employee.
-- Facts, cases and recommendations are stored the first time they are made, so a retried step
-- never asks a model twice and the person reads exactly what was decided on.

CREATE TABLE weekly_reviews (
    tenant_id       uuid        NOT NULL,
    review_id       uuid        NOT NULL,
    week_start      timestamptz NOT NULL,
    week_end        timestamptz NOT NULL CHECK (week_end > week_start),
    status          text        NOT NULL DEFAULT 'collecting'
                    CHECK (status IN ('collecting', 'recommending', 'summarising', 'done', 'failed')),
    started_by      text        NOT NULL,
    people          integer     NOT NULL DEFAULT 0,
    standing        jsonb,       -- where the company stands: computed figures and the co-CEO's note
    error           text        NOT NULL DEFAULT '',
    idempotency_key text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    PRIMARY KEY (tenant_id, review_id),
    UNIQUE (tenant_id, idempotency_key)
);

CREATE INDEX weekly_reviews_recent ON weekly_reviews (tenant_id, created_at DESC);

CREATE TABLE weekly_reports (
    tenant_id      uuid        NOT NULL,
    review_id      uuid        NOT NULL,
    employee_id    text        NOT NULL,
    person         jsonb       NOT NULL,   -- who they were that week: title, lead, model, salary
    facts          jsonb       NOT NULL,   -- from the task and run modules, not from the employee
    "case"         jsonb       NOT NULL,   -- the employee's own account (a claim)
    recommendation jsonb,                  -- its lead's, once made
    verdict        text        CHECK (verdict IN ('keep', 'watch', 'let_go')),
    verdict_note   text        NOT NULL DEFAULT '',
    decided_by     text,
    decided_at     timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, review_id, employee_id),
    FOREIGN KEY (tenant_id, review_id) REFERENCES weekly_reviews (tenant_id, review_id),
    CHECK ((verdict IS NULL) = (decided_at IS NULL))
);

CREATE INDEX weekly_reports_employee ON weekly_reports (tenant_id, employee_id, created_at DESC);

ALTER TABLE weekly_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE weekly_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON weekly_reviews
    USING (tenant_id = current_setting('app.tenant_id')::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);

ALTER TABLE weekly_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE weekly_reports FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON weekly_reports
    USING (tenant_id = current_setting('app.tenant_id')::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);

GRANT SELECT, INSERT, UPDATE ON weekly_reviews TO wfk_app;
GRANT SELECT, INSERT, UPDATE ON weekly_reports TO wfk_app;
