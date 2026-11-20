# Offboarding, model settings and the employee pop-up: design

## Why

The person runs the AI organisation like a company. People leave: an employee can be offboarded at any
moment, its team and leads hear about it, and later it can be deleted. The models employees think with
should not be fixed in a config file: the person adds providers (Azure AI Foundry, Azure OpenAI, Anthropic
with an API key or an auth token, OpenAI or any OpenAI-compatible endpoint) and as many models as they like.
Everyone in the company reports to the co-CEO, not straight to the person. Clicking someone on the chart
opens a pop-up with everything about them: who they are, what they cost, what they are doing right now and
their local time.

## Decisions the person made

- Collapse and expand on the org chart are removed; the whole chart always shows and a click opens the pop-up.
- Offboard, then delete. Offboarding stops the employee now, cancels its open tasks, moves its reports to its
  manager, and messages its team and its leads up to the department head; its history stays. Deleting is only
  for someone already offboarded and removes them from every list for good, after a confirmation. Past tasks
  and weekly reports keep their id and name.

## Goals

- Everyone but the co-CEO has a manager. A new employee with none goes under the co-CEO; when a co-CEO is
  named, everyone without a manager moves under it. Existing data is fixed by the same rule.
- Offboarding, durable and once: the state change and its event commit together; the collaboration module
  consumes `employee.offboarded` through its inbox and sends the messages and cancels the tasks exactly once.
- An offboarded employee never runs again and cannot be resumed.
- Model settings: providers and models added and removed from the web app. Credentials go to the Model
  Gateway, which stores them encrypted; our databases hold only what is safe to show (provider, base URL,
  the last 4 characters of the key). A model can be tested with one tiny call before anyone uses it.
- Every model choice in the product (hire, new version, model requests) comes from that catalog.
- An employee pop-up: identity, place, model, salary, time zone and local time, what it is doing now (open
  tasks and the step its run is on), this week's work and cost, its last weekly verdict, pending model
  requests, and actions (give a task, open the full page, offboard, delete).

## Non-goals

- Rehiring an offboarded employee (hire a new one).
- Provider kinds beyond the four above in this phase (Bedrock, Vertex and others follow the same pattern).
- Secrets in OpenBao (Phase 10); locally the gateway's own encrypted store holds them.

## Approaches considered for model settings

- **A. Edit the gateway's config file and restart it.** Simple, but needs a restart per change and puts keys in
  a file. Rejected.
- **B. Our own table with the keys, pushed to the gateway.** Keys would live in two places. Rejected.
- **C. The gateway's own database (LiteLLM `STORE_MODEL_IN_DB`), managed through its admin API by a new
  `models` module in core-python.** Chosen: keys live only in the gateway, encrypted with a salt key; changes
  apply at once; the `models` module keeps the catalog's safe metadata and is the one place that talks to the
  gateway's admin API. Verified with a spike: models added at runtime are stored encrypted and `/model/info`
  never returns keys.

## The design

### Reporting lines (workforce)

Migration: employees without a manager who are not the co-CEO move under the co-CEO (when there is one).
`check_placement` refuses no manager for anyone but the co-CEO once a co-CEO exists; placing with an empty
manager means the co-CEO. Creating or hiring with no manager places under the co-CEO. Naming a co-CEO adopts
everyone without a manager. Every move emits `employee.placed`.

Time zone: `employees.time_zone` (IANA name, default `UTC`), set by the person (`SetTimeZone`).

### Offboarding and deleting (workforce, collaboration, agent_runtime)

- `employees.status` gains `offboarded`, with `offboarded_at`, `offboarded_by` and `offboard_reason`.
- `OffboardEmployee` (person only), one transaction: status, reports move to its manager (the co-CEO's reports
  go to the person), a department it heads loses its head, pending model requests it asked for are rejected
  and those it was to decide go to the next approver, and `employee.offboarded` carries who to inform:
  its direct reports, its peers under the same manager, and every manager above it up to its department's head
  (or the co-CEO when it has no department). Offboarding twice is a no-op.
- `DeleteEmployee` (person only, offboarded only): removes the employee, its versions and model requests;
  `employee.deleted` keeps its id and name.
- Offboarded and deleted employees are left out of the org chart; the employee list shows offboarded people
  as such. Resume refuses them.
- Collaboration consumes `employee.offboarded` from the `EMPLOYEES` stream (inbox `collaboration-offboarding`):
  a message to each person to inform, from the person, and `CancelTask` for each open task. Each action is
  keyed so a redelivery repeats nothing.
- agent_runtime refuses to run any employee that is not active.

### Models (new module `models` in core-python)

`models_db` table `models`: id, name (what employees and runs use), provider kind, provider model or
deployment, base URL, API version, key hint, who added it, when. API `wfk.model_service.v1.ModelService`:
`ListModels` (built-in models from the gateway config plus added ones), `AddModel`, `RemoveModel`,
`TestModel`. Adding writes the gateway first (idempotent on the model id), then the row; removing removes the
row, then the gateway entry; built-in models cannot be removed. Workforce asks `ListModels` for the allowed
names (falling back to `WFK_ALLOWED_MODELS` only when the module cannot be reached).

### Web app

- Organisation: no collapse; a click on a card opens the employee pop-up.
- Employee pop-up (also from the Employees list): everything above, live (it refreshes while open).
- Employees: offboard and delete, with confirmations; offboarded people marked.
- Settings: models, add (provider form), test, remove.

## Left to the builder

Exact copy, layout, the pop-up's refresh rate, and test cases.
