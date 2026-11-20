// One employee, everything about them: who they are, what they cost, what they are doing right
// now and their local time (the pop-up). And leaving: offboarding and deleting, which only a
// person can do.

import type { Backends } from "@/lib/api-client/grpc";
import { bad, type Caller, str, tenant } from "@/lib/api/http";
import { modelRequest, person } from "@/lib/api/org";
import { run, task } from "@/lib/api/tasks";

type Msg = Record<string, unknown>;

const ID = /^[a-z][a-z0-9-]{1,62}$/;
function id(v: string): string {
    if (!ID.test(v)) throw bad("employee must be lowercase letters, digits and dashes");
    return v;
}

const ts = (d: Date) => ({ seconds: Math.floor(d.getTime() / 1000), nanos: 0 });

/** Offboard: they stop now, their reports move up, the team and leads are told. */
export async function offboard(b: Backends, c: Caller, employee: string, body: Msg) {
    const r = await b.workforce.call<Msg>("OffboardEmployee", {
        tenant: tenant(c),
        employeeId: id(employee),
        reason: str(body.reason, "reason", { max: 2000 }),
    });
    return {
        employee: person(r.employee as Msg),
        informed: (r.informed as string[]) ?? [],
        reports_moved: (r.reportsMoved as string[]) ?? [],
    };
}

/** Delete someone already offboarded, for good. */
export async function remove(b: Backends, c: Caller, employee: string) {
    await b.workforce.call<Msg>("DeleteEmployee", { tenant: tenant(c), employeeId: id(employee) });
    return { deleted: employee };
}

export async function setTimeZone(b: Backends, c: Caller, employee: string, body: Msg) {
    const r = await b.workforce.call<Msg>("SetTimeZone", {
        tenant: tenant(c),
        employeeId: id(employee),
        timeZone: str(body.time_zone, "time_zone", { required: true, max: 64 }),
    });
    return person(r.employee as Msg);
}

async function quietly<T>(fn: () => Promise<T>, fallback: T): Promise<T> {
    try {
        return await fn();
    } catch {
        return fallback;
    }
}

/**
 * The pop-up: one call that gathers everything. The core (who they are) must load; the rest
 * (what they are doing, their week, their last review) is shown when it can be read.
 */
export async function profile(b: Backends, c: Caller, employee: string) {
    const eid = id(employee);
    const t = tenant(c);
    const got = await b.workforce.call<Msg>("GetEmployee", { tenant: t, employeeId: eid });
    const me = person(got.employee as Msg);
    const extra = got.employee as Msg;

    const [version, chart, listed, requests] = await Promise.all([
        quietly(() => b.workforce.call<Msg>("GetVersion", { tenant: t, employeeId: eid }), null),
        quietly(() => b.workforce.call<Msg>("GetOrgChart", { tenant: t }), null),
        quietly(
            () => b.tasks.call<Msg>("ListTasks", { tenant: t, employeeId: eid, limit: 50 }),
            null,
        ),
        quietly(
            () => b.workforce.call<Msg>("ListModelRequests", { tenant: t, employeeId: eid }),
            null,
        ),
    ]);

    const people = new Map(
        (((chart?.employees as Msg[]) ?? []).map(person) ?? []).map((p) => [p.id, p]),
    );
    const depts = new Map(
        ((chart?.departments as Msg[]) ?? []).map((d) => [
            d.departmentId as string,
            d.name as string,
        ]),
    );
    const brief = (pid: string | null) => {
        const p = pid ? people.get(pid) : undefined;
        return p ? { id: p.id, name: p.name, title: p.title } : null;
    };

    const tasks = ((listed?.tasks as Msg[]) ?? []).map(task);
    const open = tasks.filter((x) => ["running", "waiting_human", "queued"].includes(x.status));
    // What it is doing now: the run of its open task, newest first.
    const now = await Promise.all(
        open.slice(0, 3).map(async (x) => {
            const r = await quietly(
                () => b.runs.call<Msg>("GetRun", { tenant: t, runId: x.id }),
                null,
            );
            return { task: x, run: r ? run(r.run as Msg) : null };
        }),
    );
    const weekAgo = new Date(Date.now() - 7 * 24 * 3600 * 1000);
    const inWeek = (iso: string | null) => !!iso && new Date(iso) >= weekAgo;
    const usage = await quietly(
        () =>
            b.runs.call<Msg>("GetEmployeeUsage", {
                tenant: t,
                employeeId: eid,
                since: ts(weekAgo),
                until: ts(new Date(Date.now() + 60_000)),
            }),
        null,
    );

    // The last weekly review that covered them, and the person's verdict on it.
    const review = await quietly(async () => {
        const list = await b.collaboration.call<Msg>("ListWeeklyReviews", { tenant: t, limit: 5 });
        for (const rv of (list.reviews as Msg[]) ?? []) {
            if (rv.status !== "done") continue;
            const full = await b.collaboration.call<Msg>("GetWeeklyReview", {
                tenant: t,
                reviewId: rv.reviewId,
            });
            const mine = ((full.reports as Msg[]) ?? []).find((r) => r.employeeId === eid);
            if (mine) {
                return {
                    review_id: rv.reviewId as string,
                    recommendation: (mine.recommendation as string) || null,
                    recommended_by: (mine.recommendedBy as string) || null,
                    verdict: (mine.verdict as string) || null,
                    justified: (mine.justified as string) || null,
                };
            }
        }
        return null;
    }, null);

    const v = version?.version as Msg | undefined;
    return {
        employee: {
            ...me,
            time_zone: (extra.timeZone as string) || "UTC",
            offboard_reason: (extra.offboardReason as string) || null,
            department: me.department_id ? (depts.get(me.department_id) ?? me.department_id) : null,
        },
        version: v
            ? {
                  version: v.version as number,
                  role: v.role as string,
                  instructions: v.instructions as string,
                  model: v.model as string,
                  tools: ((v.toolGrants as Msg[]) ?? []).map((g) => g.tool as string),
              }
            : null,
        manager: brief(me.manager_id),
        co_ceo: brief([...people.values()].find((p) => p.is_co_ceo)?.id ?? null),
        reports: [...people.values()]
            .filter((p) => p.manager_id === eid)
            .map((p) => ({ id: p.id, name: p.name, title: p.title })),
        now: now.map(({ task: x, run: r }) => ({
            task_id: x.id,
            title: x.title,
            status: x.status,
            since: x.updated_at,
            steps: r?.steps ?? 0,
            cost_usd: r?.cost_usd ?? "0",
        })),
        week: {
            finished: tasks.filter((x) => x.status === "completed" && inWeek(x.updated_at)).length,
            failed: tasks.filter(
                (x) => ["failed", "cancelled"].includes(x.status) && inWeek(x.updated_at),
            ).length,
            open: open.length,
            runs: Number(usage?.runs ?? 0),
            model_cost_usd: (usage?.costUsd as string) || "0",
            hours: Math.round((Number(usage?.runSeconds ?? 0) / 3600) * 10) / 10,
        },
        recent: tasks
            .filter((x) => !["running", "waiting_human", "queued"].includes(x.status))
            .slice(0, 5)
            .map((x) => ({ task_id: x.id, title: x.title, status: x.status, at: x.updated_at })),
        last_review: review,
        model_requests: ((requests?.requests as Msg[]) ?? []).slice(0, 3).map(modelRequest),
    };
}
