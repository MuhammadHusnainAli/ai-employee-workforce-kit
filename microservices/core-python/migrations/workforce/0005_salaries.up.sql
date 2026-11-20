-- Salaries. A salary is the bar an employee's work has to clear each week, set by the person:
-- an amount per hour or per year, in US dollars. Null until set.

ALTER TABLE employees
    ADD COLUMN salary_usd    numeric(12, 2) CHECK (salary_usd > 0),
    ADD COLUMN salary_period text CHECK (salary_period IN ('hour', 'year')),
    ADD CONSTRAINT employees_salary_complete CHECK ((salary_usd IS NULL) = (salary_period IS NULL));
