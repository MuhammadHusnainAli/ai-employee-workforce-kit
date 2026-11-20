// Weekly reviews: every employee's week, reported to the CEO (the person), who decides whether
// the work justified the salary. The facts come from the platform; the employee's case is a claim;
// its lead recommends; only the person decides, and "let go" pauses the employee.

import type { Backends } from "@/lib/api-client/grpc";
import { bad, type Caller, isUuid, iso, str, tenant } from "@/lib/api/http";

type Msg = Record<string, unknown>;

export const VERDICTS = ["keep", "watch", "let_go"] as const;

function uuid(v: string, name: string): string {
    if (!isUuid(v)) throw bad(`${name} must be a UUID`);
    return v;
}

function standing(s: Msg | null | undefined) {
    const x = s ?? {};
    return {
        payroll_usd: (x.payrollUsd as string) || "0",
        model_cost_usd: (x.modelCostUsd as string) || "0",
        people: (x.people as number) ?? 0,
        unpaid: (x.unpaid as number) ?? 0,
        idle: (x.idle as number) ?? 0,
        recommended: (x.recommended as Record<string, number>) ?? {},
        where_we_stand: (x.whereWeStand as string) ?? "",
        strong: (x.strong as string[]) ?? [],
        concerns: (x.concerns as string[]) ?? [],
        by: (x.by as string) || null,
    };
}

export function review(r: Msg) {
    return {
        id: r.reviewId as string,
        week_start: iso(r.weekStart),
        week_end: iso(r.weekEnd),
        status: r.status as string,
        started_by: r.startedBy as string,
        people: (r.people as number) ?? 0,
        standing: r.status === "done" ? standing(r.standing as Msg) : null,
        error: (r.error as string) || null,
        created_at: iso(r.createdAt),
        finished_at: iso(r.finishedAt),
    };
}

const items = (raw: unknown) =>
    ((raw as Msg[]) ?? []).map((t) => ({
        task_id: t.taskId as string,
        title: t.title as string,
        status: t.status as string,
        output: (t.output as string) ?? "",
    }));

export function report(r: Msg) {
    return {
        employee_id: r.employeeId as string,
        name: r.name as string,
        title: (r.title as string) ?? "",
        department_id: (r.departmentId as string) || null,
        manager_id: (r.managerId as string) || null,
        is_co_ceo: Boolean(r.isCoCeo),
        model: (r.model as string) ?? "",
        weekly_salary_usd: (r.weeklySalaryUsd as string) || null,
        facts: {
            finished: items(r.finished),
            failed: items(r.failed),
            open: items(r.open),
            runs: (r.runs as number) ?? 0,
            completed_runs: (r.completedRuns as number) ?? 0,
            failed_runs: (r.failedRuns as number) ?? 0,
            tokens: Number(r.tokens ?? 0),
            model_cost_usd: (r.modelCostUsd as string) || "0",
            run_hours: (r.runHours as number) ?? 0,
            capped: Boolean(r.capped),
            idle: Boolean(r.idle),
        },
        case: {
            summary: (r.caseSummary as string) ?? "",
            highlights: ((r.highlights as Msg[]) ?? []).map((h) => ({
                task_id: h.taskId as string,
                worth: h.worth as string,
            })),
            justified: (r.justified as string) || "unclear",
            why: (r.why as string) ?? "",
            struck: (r.struck as number) ?? 0,
            fallback: Boolean(r.caseFallback),
        },
        recommendation: {
            by: (r.recommendedBy as string) || null,
            verdict: (r.recommendation as string) || null,
            reason: (r.recommendationReason as string) ?? "",
            automatic: Boolean(r.recommendationAutomatic),
        },
        verdict: (r.verdict as string) || null,
        verdict_note: (r.verdictNote as string) ?? "",
        decided_by: (r.decidedBy as string) || null,
        decided_at: iso(r.decidedAt),
    };
}

export async function listReviews(b: Backends, c: Caller) {
    const r = await b.collaboration.call<Msg>("ListWeeklyReviews", {
        tenant: tenant(c),
        limit: 20,
    });
    return { reviews: ((r.reviews as Msg[]) ?? []).map(review) };
}

/** Ask every employee for this week's report (the 7 days up to now). */
export async function startReview(b: Backends, c: Caller, key: { value: string }) {
    const r = await b.collaboration.call<Msg>("StartWeeklyReview", {
        tenant: tenant(c),
        idempotencyKey: key,
    });
    return review(r.review as Msg);
}

export async function getReview(b: Backends, c: Caller, id: string) {
    const r = await b.collaboration.call<Msg>("GetWeeklyReview", {
        tenant: tenant(c),
        reviewId: uuid(id, "id"),
    });
    return {
        review: review(r.review as Msg),
        reports: ((r.reports as Msg[]) ?? []).map(report),
    };
}

/** The person's verdict on one employee: keep, watch or let_go (pauses the employee). */
export async function decideReport(
    b: Backends,
    c: Caller,
    id: string,
    employee: string,
    body: Msg,
) {
    const verdict = str(body.verdict, "verdict", { required: true, max: 10 });
    if (!(VERDICTS as readonly string[]).includes(verdict)) {
        throw bad("verdict must be keep, watch or let_go");
    }
    const r = await b.collaboration.call<Msg>("DecideReport", {
        tenant: tenant(c),
        reviewId: uuid(id, "id"),
        employeeId: str(employee, "employee", { required: true, max: 63 }),
        verdict,
        note: str(body.note, "note", { max: 2000 }),
    });
    return { report: report(r.report as Msg), paused: Boolean(r.paused) };
}
