ALTER TABLE employees
    DROP CONSTRAINT employees_salary_complete,
    DROP COLUMN salary_period,
    DROP COLUMN salary_usd;
