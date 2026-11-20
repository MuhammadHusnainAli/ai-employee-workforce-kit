REVOKE DELETE ON employees, employee_versions, model_requests FROM wfk_app;

CREATE OR REPLACE FUNCTION employee_versions_are_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'employee versions are immutable: publish a new version instead'
        USING ERRCODE = 'restrict_violation';
END
$$;

ALTER TABLE model_requests
    ADD FOREIGN KEY (tenant_id, approver_id) REFERENCES employees (tenant_id, employee_id);

UPDATE employees SET status = 'paused' WHERE status = 'offboarded';
ALTER TABLE employees
    DROP CONSTRAINT employees_offboarded_when,
    DROP COLUMN offboard_reason,
    DROP COLUMN offboarded_by,
    DROP COLUMN offboarded_at,
    DROP CONSTRAINT employees_status_check;
ALTER TABLE employees ADD CONSTRAINT employees_status_check CHECK (status IN ('active', 'paused'));
