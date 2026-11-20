# Pay, weekly reports and model requests: design

## Why

The person runs the AI organisation like a real company. Every employee has a salary. Once a week,
when the person asks, every employee reports on its week to the CEO (the person), who decides
whether the work justified the salary: keep, watch, or let go. Employees know the company: who
their lead is, who the co-CEO is, and which model everyone thinks with. An employee can ask for a
stronger model, and its department head approves or refuses it.

The salary is the bar, not a budget: if Ivy is paid $500 a week, her tasks that week must be worth
$500. The real model cost is shown beside it as a fact; it never stops her working.

## Goals

- A salary per employee: an amount per hour or per year, shown as a weekly figure (40 hours a
  week, 52 weeks a year).
- Weekly reports on demand: one per active employee, delivered to the person, who records a
  verdict per employee. "Let go" pauses the employee (reversible), never deletes.
- Reports that can be trusted: facts come from the platform, not from the employee.
- Employees can find colleagues (by name, title or department) and see each one's lead, title,
  department, model and salary; they already ask colleagues questions with `ask_colleague`.
- Model requests: an employee asks for another model with a reason; its department head decides.
  Approval publishes a new version with the new model; running tasks keep their version.

## Non-goals

- A scheduled weekly run (the person asks; a Temporal schedule can come later).
- Payroll, currencies other than US dollars, or real money moving.
- An independent assessor scoring each task (approach C below); the report keeps room for it.

## Anti-goals

- An employee grading itself with nobody checking: the report must not be self-praise.
- Firing by a model: only the person lets someone go.
- An employee approving its own model upgrade, or a model deciding who approves.

## Approaches considered

- **A. Self-report only.** Cheap, but a model defending its own job says yes. Rejected.
- **B. Recorded facts, then the employee's case, then its lead's recommendation; the person
  decides.** Chosen: grounded, nobody grades their own work, the person keeps the final say.
- **C. B plus an independent assessor.** More trustworthy, more model calls. Left for later
  through the evaluation module.

## The design

### Salary (workforce)

`employees` gains `salary_usd numeric(12,2)` and `salary_period text` (`hour` or `year`), both null
until set. `SetSalary` (person only) sets or clears it; `Hire` takes an optional salary. The
`Employee` message carries `salary_usd`, `salary_period` and, in the org chart, the active
version's `model`. Weekly salary: hour x 40, year / 52 (domain function, rounded to cents).

### Model requests (workforce)

Table `model_requests`: who asks, from and to model, reason, approver, status (`pending`,
`approved`, `rejected`), decision, the version it produced. Rules (domain, no I/O):

- An employee asks only for itself, for a model on the allowed list (`local-mock`, `claude-haiku`,
  `claude-sonnet`), different from its current one. One pending request per employee.
- The approver is the head of the employee's department; if there is none, or the employee is the
  head, the co-CEO; if the employee is the co-CEO, the person. The approver is fixed when the
  request is made.
- The approver (an employee actor with that id) or any person may decide. Anyone else gets
  `PERMISSION_DENIED`. Approval copies the active version with the new model and publishes it in
  the same transaction, so a request is never approved without its version.

`RequestModelChange`, `ListModelRequests` (filter by status, approver, employee),
`DecideModelRequest`. Events `employee.model_requested`, `employee.model_decided`.

### Usage per employee (agent_runtime)

`GetEmployeeUsage(employee_id, since, until)`: runs, tokens, model cost and time on runs from the
run ledger. New index `runs (tenant_id, employee_id, created_at)`.

### Org tools (agent_runtime)

- `list_team(query="")` adds each person's model and weekly salary, and filters by name, title or
  department when a query is given.
- `request_model_change(model, reason)` asks; when the approver is an employee, it also gives the
  approver a task to decide (so the decision happens, not only waits).
- `decide_model_request(request_id, approve, note)` for approvers.
- Org tools follow the org, not the version: an employee whose version grants `list_team` also gets
  the newer org tools, so existing employees need no new version.

### Weekly reports (collaboration)

A `WeeklyReview` workflow on queue `collab`, started by the person (`StartWeeklyReview`), covering
the last 7 days (or a given week):

1. Roster: every active employee, with title, lead, model and salary.
2. Facts per employee, from the platform: tasks finished, failed, cancelled, still open, with ids,
   titles and outputs; runs, tokens, model cost, time on runs; weekly salary.
3. The employee's case: one model call with its own model. The facts are given as data. It answers
   in JSON: a summary, highlights that each cite a task id and say what it was worth, and whether
   it believes the week justified its salary. Citations of tasks not in its facts are struck and
   counted; unreadable output becomes a plain fallback marked as such. Nobody with no tasks gets a
   model call: a fixed "no work recorded" report.
4. The lead's recommendation: its manager (or the co-CEO; the co-CEO itself gets none) reads the
   facts and the case and recommends keep, watch or let go with a reason (one model call; idle
   employees get "watch" without a call).
5. The co-CEO's company summary for the person: where we stand, payroll against work.
6. The person records a verdict per report (`DecideReport`): keep, watch, let go. Let go pauses
   the employee through workforce.

Each model answer is stored on first success, so a retried activity never asks again. Untrusted
text (task outputs, the employee's case) is fenced as data in every prompt. Tables
`weekly_reviews` and `weekly_reports` in `collab_db`.

### Web app

Salary on hire and on the employee pane (editable), model and salary on org cards, model requests
on the employee pane (the person can decide too), and a Weekly reports page: start a review, see
the company summary, each employee's facts, case and lead recommendation, and decide.

## Left to the builder

Prompt wording, JSON shapes, page layout, test cases, and how the review is shown live.
