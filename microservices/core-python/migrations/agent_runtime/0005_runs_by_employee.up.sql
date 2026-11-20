-- Usage per employee: the weekly report sums an employee's runs in a window.
CREATE INDEX runs_employee ON runs (tenant_id, employee_id, created_at);
