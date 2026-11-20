-- Offboarding and deleting. An offboarded employee has left: it never runs again, its reports
-- moved to its manager and its history stays. Deleting removes an offboarded employee for good.

ALTER TABLE employees DROP CONSTRAINT employees_status_check;
ALTER TABLE employees
    ADD CONSTRAINT employees_status_check CHECK (status IN ('active', 'paused', 'offboarded')),
    ADD COLUMN offboarded_at   timestamptz,
    ADD COLUMN offboarded_by   text,
    ADD COLUMN offboard_reason text NOT NULL DEFAULT '' CHECK (length(offboard_reason) <= 2000),
    ADD CONSTRAINT employees_offboarded_when CHECK ((status = 'offboarded') = (offboarded_at IS NOT NULL));

-- Who decided an old model request stays as history even after that employee is deleted.
ALTER TABLE model_requests DROP CONSTRAINT model_requests_tenant_id_approver_id_fkey;

-- Versions stay immutable, except that deleting an employee removes its versions: the deleting
-- transaction names the employee in wfk.deleting_employee, and only those rows may go.
CREATE OR REPLACE FUNCTION employee_versions_are_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('wfk.deleting_employee', true) = OLD.employee_id THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'employee versions are immutable: publish a new version instead'
        USING ERRCODE = 'restrict_violation';
END
$$;

GRANT DELETE ON employees, employee_versions, model_requests TO wfk_app;
