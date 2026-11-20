# Workforce Service

| | |
|---|---|
| **Scope** | cell |
| **Language** | Python |
| **Database** | `workforce_db` on `pg-app` |

## Purpose
Defines AI employees: role, instructions, model policy, tool grants, knowledge bindings and guardrails, as immutable versions.

## Owns
- employees
- employee_versions (immutable blueprints)
- departments, titles, reporting lines and the one co-CEO (who reports to the person). Everyone else reports
  to someone: once there is a co-CEO, no manager means the co-CEO, on create, hire and placing, and naming a
  co-CEO moves everyone without a manager under it
- time zones (IANA, `UTC` until set; a person sets them)
- offboarding: an offboarded employee has left (never runs again, cannot be resumed, leaves the org chart, its
  history stays); deleting removes an offboarded employee, its versions and model requests
- hire_requests (an employee asks; only a person approves)
- salaries: an amount per hour or per year, shown as a weekly figure (40 hours, or a year over 52 weeks). The
  salary is the bar an employee's week has to clear, not a budget: it never stops anyone working
- model_requests: an employee asks to think with another model; the approver is fixed when it asks (the head of
  its department, else the co-CEO, else the person)
- schedules (→ Temporal Schedules)

## API
- employee CRUD · `PublishVersion` · `SetActiveVersion` (rollback)
- `GetVersion(id)` (used by runs, cached)
- `PauseEmployee` / `ResumeEmployee`
- org chart: `CreateDepartment` · `ListDepartments` · `PlaceEmployee` · `GetOrgChart` · `CanDelegate`
- hiring (a person only, actor kind HUMAN): `HireEmployee` · `DecideHireRequest`; anyone: `RequestHire` ·
  `ListHireRequests`. A hire is one transaction: employee, version 1 with the default org tools, place.
- pay (a person only): `SetSalary`; a hire may carry a salary. `Employee` carries the salary, its weekly figure
  and the active version's model, so the org chart shows who thinks with what and what they cost
- leaving (a person only): `OffboardEmployee` (one transaction: its reports move to its manager, a department
  it heads loses its head, its open model request is refused and those it was to decide go to the next
  approver; `employee.offboarded` names who to inform: its reports, its peers and its leads up to the
  department head, or the co-CEO) · `DeleteEmployee` (offboarded only) · `SetTimeZone`
- models: `RequestModelChange` (an employee, for itself only; one open request each; models from
  the models module's catalog, or `WFK_ALLOWED_MODELS` when it cannot be reached) · `ListModelRequests` · `DecideModelRequest` (the approver or any person; anyone else
  `PERMISSION_DENIED`). Approval copies the active version with the new model and publishes it in the same
  transaction; running tasks keep the version they started with.

## Events
| Direction | Subjects |
|---|---|
| In | `brain.version_promoted` |
| Out | `employee.created` · `employee.version_published` · `employee.paused` · `employee.department_created` · `employee.placed` · `employee.hire_requested` · `employee.hire_decided` · `employee.salary_set` · `employee.model_requested` · `employee.model_decided` · `employee.time_zone_set` · `employee.offboarded` · `employee.deleted` |

## Depends on
- Evaluation Service (gate before publishing)
- Temporal (schedules, pause batch signals)

## Scaling
Read-heavy; ≥ 3 replicas with version cache.

## Failure behaviour
Runs pin a version at start, so edits or outages never change in-flight behaviour.

## Folder layout (inside core-python)
A module of `core-python` ([ADR-0017](../../../../architecture/adr/0017-two-backend-services.md)) on port
7001 (gRPC, with gRPC health). Teams, schedules and the evaluation gate before publishing come in later phases.

```
core-python/
  contracts/                  common types + this service's API (wfk.workforce_service.v1)
  migrations/workforce/       workforce_db: employees, employee_versions (immutable, enforced by a trigger)
  src/core_python/workforce/
    api/                      WorkforceService gRPC
    domain/                   version rules: tool grants, tiers, auto-approve, limits
    adapters/                 Postgres repository; events through the outbox, relayed to the EMPLOYEES stream
  tests/workforce/
```

## Rules (every module)
- Owns exactly one database and one role; never reads another service's tables.
- Every state change writes its event to the `outbox` table in the same transaction.
- Every consumer dedupes through the `inbox` table.
- Every call has a deadline; every mutating call has an idempotency key.
- Exposes `/healthz` (liveness) and `/readyz` (readiness), OTLP traces, metrics and logs.

## Architecture references
- [Service catalog](../../../../architecture/services.md)
