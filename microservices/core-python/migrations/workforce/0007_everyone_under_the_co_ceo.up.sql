-- Everyone but the co-CEO has a manager: whoever reported straight to the person moves under the
-- co-CEO (the service keeps it so from now on). And each employee has a time zone (IANA name).

UPDATE employees e
   SET manager_id = c.employee_id, updated_at = now()
  FROM employees c
 WHERE c.tenant_id = e.tenant_id
   AND c.is_co_ceo
   AND e.manager_id IS NULL
   AND NOT e.is_co_ceo;

ALTER TABLE employees
    ADD COLUMN time_zone text NOT NULL DEFAULT 'UTC' CHECK (length(time_zone) BETWEEN 1 AND 64);
