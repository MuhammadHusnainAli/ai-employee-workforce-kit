// The organisation: departments, who reports to whom, hiring, and goals for the co-CEO.
// The person using the web app is the CEO; one employee is the co-CEO and runs the company
// day to day. Hiring costs money, so only the person hires or approves a hire request.

import type { Backends } from "@/lib/api-client/grpc";
import { ApiError, bad, type Caller, iso, str, tenant } from "@/lib/api/http";
import { task } from "@/lib/api/tasks";

type Msg = Record<string, unknown>;

const ID = /^[a-z][a-z0-9-]{1,62}$/;
const lower = (v: unknown, prefix: string) =>
    String(v ?? "")
        .replace(prefix, "")
        .toLowerCase();

function id(v: unknown, name: string, required = true): string {
    const s = str(v, name, { required, max: 63 });
    if (s && !ID.test(s)) {
        throw bad(
            `${name} must start with a letter and use only lower-case letters, digits and "-"`,
        );
    }
    return s;
}

export function person(e: Msg) {
    return {
        id: e.employeeId as string,
        name: e.name as string,
        title: (e.title as string) ?? "",
        department_id: (e.departmentId as string) || null,
        manager_id: (e.managerId as string) || null,
        is_co_ceo: Boolean(e.isCoCeo),
        status: lower(e.status, "EMPLOYEE_STATUS_"),
        active_version: e.activeVersion ?? 0,
        model: (e.model as string) || null,
        salary_usd: (e.salaryUsd as string) || null,
        salary_period: (e.salaryPeriod as string) || null,
        weekly_salary_usd: (e.weeklySalaryUsd as string) || null,
    };
}

const MONEY = /^\d{1,8}(\.\d{1,2})?$/;

/** A salary from the body: {salary_usd, salary_period} ("hour" or "year"); empty means none. */
function salary(body: Msg): { salaryUsd: string; salaryPeriod: string } {
    const amount = String(body.salary_usd ?? "").trim();
    const period = String(body.salary_period ?? "").trim();
    if (!amount) return { salaryUsd: "", salaryPeriod: "" };
    if (!MONEY.test(amount) || Number(amount) <= 0) {
        throw bad("salary_usd must be a dollar amount above 0, like 12.50 or 52000");
    }
    if (period !== "hour" && period !== "year") throw bad('salary_period must be "hour" or "year"');
    return { salaryUsd: amount, salaryPeriod: period };
}

export function modelRequest(r: Msg) {
    return {
        id: r.requestId as string,
        employee_id: r.employeeId as string,
        from_model: r.fromModel as string,
        to_model: r.toModel as string,
        reason: (r.reason as string) ?? "",
        approver_id: (r.approverId as string) || null,
        status: lower(r.status, "MODEL_REQUEST_STATUS_"),
        decided_by: (r.decidedBy as string) || null,
        decision_note: (r.decisionNote as string) ?? "",
        new_version: (r.newVersion as number) || null,
        created_at: iso(r.createdAt),
        decided_at: iso(r.decidedAt),
    };
}

export function department(d: Msg) {
    return {
        id: d.departmentId as string,
        name: d.name as string,
        head: (d.headEmployeeId as string) || null,
        created_at: iso(d.createdAt),
    };
}

export function hireRequest(r: Msg) {
    const h = (r.hire as Msg) ?? {};
    return {
        id: r.requestId as string,
        employee_id: h.employeeId as string,
        name: h.name as string,
        title: (h.title as string) ?? "",
        department_id: (h.departmentId as string) || null,
        manager_id: (h.managerId as string) || null,
        role: (h.role as string) ?? "",
        instructions: (h.instructions as string) ?? "",
        model: (h.model as string) ?? "",
        max_cost_usd: (h.maxCostUsd as string) || null,
        is_co_ceo: Boolean(h.isCoCeo),
        department_head: Boolean(h.departmentHead),
        reason: (r.reason as string) ?? "",
        requested_by: r.requestedBy as string,
        status: lower(r.status, "HIRE_REQUEST_STATUS_"),
        decided_by: (r.decidedBy as string) || null,
        decision_note: (r.decisionNote as string) ?? "",
        created_at: iso(r.createdAt),
    };
}

export async function getOrg(b: Backends, c: Caller) {
    const chart = await b.workforce.call<Msg>("GetOrgChart", { tenant: tenant(c) });
    const pending = await b.workforce.call<Msg>("ListHireRequests", {
        tenant: tenant(c),
        status: "HIRE_REQUEST_STATUS_PENDING",
    });
    return {
        people: ((chart.employees as Msg[]) ?? []).map(person),
        departments: ((chart.departments as Msg[]) ?? []).map(department),
        hire_requests: ((pending.requests as Msg[]) ?? []).map(hireRequest),
    };
}

export async function createDepartment(b: Backends, c: Caller, body: Msg) {
    const r = await b.workforce.call<Msg>("CreateDepartment", {
        tenant: tenant(c),
        departmentId: id(body.id, "id"),
        name: str(body.name, "name", { required: true, max: 200 }),
    });
    return department(r.department as Msg);
}

/** Hire: create the employee, publish its first version and place it, in one call. */
export async function hire(b: Backends, c: Caller, key: { value: string }, body: Msg) {
    const maxCost = String(body.max_cost_usd ?? "");
    if (maxCost && !/^\d+(\.\d{1,4})?$/.test(maxCost)) {
        throw bad("max_cost_usd must be a dollar amount like 0.50");
    }
    const h = {
        employeeId: id(body.id, "id"),
        name: str(body.name, "name", { required: true, max: 200 }),
        title: str(body.title, "title", { max: 200 }),
        departmentId: id(body.department_id, "department_id", false),
        managerId: id(body.manager_id, "manager_id", false),
        isCoCeo: Boolean(body.is_co_ceo),
        departmentHead: Boolean(body.department_head),
        role: str(body.role, "role", { required: true, max: 2000 }),
        instructions: str(body.instructions, "instructions", { max: 50_000 }),
        model: str(body.model, "model", { required: true, max: 200 }),
        maxCostUsd: maxCost,
        ...salary(body),
    };
    const r = await b.workforce.call<Msg>("HireEmployee", {
        tenant: tenant(c),
        idempotencyKey: key,
        hire: h,
    });
    return person(r.employee as Msg);
}

/** Move someone in the chart: title, department, manager. */
export async function place(b: Backends, c: Caller, employee: string, body: Msg) {
    const r = await b.workforce.call<Msg>("PlaceEmployee", {
        tenant: tenant(c),
        employeeId: id(employee, "employee"),
        title: str(body.title, "title", { max: 200 }),
        departmentId: id(body.department_id, "department_id", false),
        managerId: id(body.manager_id, "manager_id", false),
        isCoCeo: Boolean(body.is_co_ceo),
        departmentHead: Boolean(body.department_head),
    });
    return person(r.employee as Msg);
}

export async function decideHire(b: Backends, c: Caller, requestId: string, body: Msg) {
    if (typeof body.approved !== "boolean") throw bad("approved must be true or false");
    const r = await b.workforce.call<Msg>("DecideHireRequest", {
        tenant: tenant(c),
        requestId: str(requestId, "id", { required: true, max: 100 }),
        approved: body.approved,
        note: str(body.note, "note", { max: 2000 }),
    });
    return {
        request: hireRequest(r.request as Msg),
        employee: r.employee ? person(r.employee as Msg) : null,
    };
}

/** A goal for the company: a task for the co-CEO, who hands the pieces down. */
export async function giveGoal(b: Backends, c: Caller, key: { value: string }, body: Msg) {
    const goal = str(body.goal, "goal", { required: true, max: 100_000 }).trim();
    if (!goal) throw bad("goal is required");
    const chart = await b.workforce.call<Msg>("GetOrgChart", { tenant: tenant(c) });
    const ceo = ((chart.employees as Msg[]) ?? []).find((e) => e.isCoCeo);
    if (!ceo) {
        throw new ApiError(409, "no_co_ceo", "there is no co-CEO yet: hire one first");
    }
    const r = await b.tasks.call<Msg>("CreateTask", {
        tenant: tenant(c),
        idempotencyKey: key,
        employeeId: ceo.employeeId,
        title: str(body.title, "title", { max: 200 }) || goal.slice(0, 80),
        input: goal,
        priority: 5,
    });
    return { task: task(r.task as Msg) };
}

/** Set or clear a salary (only a person can). */
export async function setSalary(b: Backends, c: Caller, employee: string, body: Msg) {
    const s = salary(body);
    const r = await b.workforce.call<Msg>("SetSalary", {
        tenant: tenant(c),
        employeeId: id(employee, "employee"),
        salaryUsd: s.salaryUsd,
        period: s.salaryPeriod,
    });
    return person(r.employee as Msg);
}

const MODEL_STATUS: Record<string, string> = {
    pending: "MODEL_REQUEST_STATUS_PENDING",
    approved: "MODEL_REQUEST_STATUS_APPROVED",
    rejected: "MODEL_REQUEST_STATUS_REJECTED",
};

/** Model requests, newest first: ?status=pending&employee=ivy. */
export async function listModelRequests(b: Backends, c: Caller, q: URLSearchParams) {
    const status = q.get("status") ?? "";
    if (status && !MODEL_STATUS[status]) throw bad("status must be pending, approved or rejected");
    const r = await b.workforce.call<Msg>("ListModelRequests", {
        tenant: tenant(c),
        status: status ? MODEL_STATUS[status] : "MODEL_REQUEST_STATUS_UNSPECIFIED",
        employeeId: id(q.get("employee") ?? "", "employee", false),
    });
    return { requests: ((r.requests as Msg[]) ?? []).map(modelRequest) };
}

/** The person decides a model request (they can overrule the department head). */
export async function decideModelRequest(b: Backends, c: Caller, requestId: string, body: Msg) {
    if (typeof body.approved !== "boolean") throw bad("approved must be true or false");
    const r = await b.workforce.call<Msg>("DecideModelRequest", {
        tenant: tenant(c),
        requestId: str(requestId, "id", { required: true, max: 100 }),
        approved: body.approved,
        note: str(body.note, "note", { max: 2000 }),
    });
    const v = r.version as Msg | null | undefined;
    return {
        request: modelRequest(r.request as Msg),
        version: v ? { version: v.version as number, model: v.model as string } : null,
    };
}
