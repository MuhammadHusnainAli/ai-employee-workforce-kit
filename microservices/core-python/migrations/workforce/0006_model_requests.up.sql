-- Model requests. An employee asks to think with another model; the head of its department (or
-- the co-CEO, or the person) decides. Approving publishes a new version with the new model in the
-- same transaction, and the request keeps that version's number.

CREATE TABLE model_requests (
    tenant_id       uuid        NOT NULL,
    request_id      uuid        NOT NULL,
    employee_id     text        NOT NULL,
    from_model      text        NOT NULL,
    to_model        text        NOT NULL,
    reason          text        NOT NULL CHECK (length(reason) BETWEEN 1 AND 2000),
    approver_id     text,       -- null: the person decides
    status          text        NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by      text,
    decision_note   text        NOT NULL DEFAULT '',
    new_version     integer,
    idempotency_key text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    decided_at      timestamptz,
    PRIMARY KEY (tenant_id, request_id),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, employee_id) REFERENCES employees (tenant_id, employee_id),
    FOREIGN KEY (tenant_id, approver_id) REFERENCES employees (tenant_id, employee_id),
    CHECK ((status = 'approved') = (new_version IS NOT NULL))
);

-- One open request per employee.
CREATE UNIQUE INDEX model_requests_one_pending
    ON model_requests (tenant_id, employee_id) WHERE status = 'pending';
CREATE INDEX model_requests_status ON model_requests (tenant_id, status, created_at DESC);

ALTER TABLE model_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE model_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON model_requests
    USING (tenant_id = current_setting('app.tenant_id')::uuid)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid);

GRANT SELECT, INSERT, UPDATE ON model_requests TO wfk_app;
