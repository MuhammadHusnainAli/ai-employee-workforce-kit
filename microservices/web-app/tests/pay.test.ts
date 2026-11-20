// Salaries, model requests and weekly reviews over fake backends.
import { describe, expect, it } from "vitest";
import { status as Code } from "@grpc/grpc-js";
import type { Backends, Service } from "@/lib/api-client/grpc";
import * as http from "@/lib/api/http";
import * as org from "@/lib/api/org";
import * as reviews from "@/lib/api/reviews";

const TENANT = "0193a7c4-0000-7000-8000-00000000d3e0";
const REVIEW = "01a1ed2a-e4bd-7110-8031-aa3e1601f3c9";
const caller: http.Caller = { tenantId: TENANT, actorId: "maria" };
const person = { tenantId: TENANT, actor: { kind: "ACTOR_KIND_HUMAN", id: "maria" } };

type Call = { method: string; request: Record<string, unknown> };

function fake(answers: Record<string, unknown | Error> = {}): Service & { calls: Call[] } {
    const calls: Call[] = [];
    return {
        calls,
        call<T>(method: string, request: object): Promise<T> {
            calls.push({ method, request: request as Record<string, unknown> });
            const a = answers[method];
            return a instanceof Error ? Promise.reject(a) : Promise.resolve((a ?? {}) as T);
        },
    };
}

function backends(over: Partial<Record<keyof Backends, Service>> = {}): Backends {
    return {
        tasks: fake(),
        runs: fake(),
        brain: fake(),
        workforce: fake(),
        collaboration: fake(),
        models: fake(),
        ...over,
    };
}

const ivy = {
    employeeId: "ivy",
    name: "Ivy",
    status: "EMPLOYEE_STATUS_ACTIVE",
    model: "claude-haiku",
    salaryUsd: "12.50",
    salaryPeriod: "hour",
    weeklySalaryUsd: "500.00",
};

describe("salaries", () => {
    it("sets a salary and shows it weekly with the model", async () => {
        const wf = fake({ SetSalary: { employee: ivy } });
        const out = await org.setSalary(backends({ workforce: wf }), caller, "ivy", {
            salary_usd: "12.50",
            salary_period: "hour",
        });
        expect(wf.calls[0]).toEqual({
            method: "SetSalary",
            request: { tenant: person, employeeId: "ivy", salaryUsd: "12.50", period: "hour" },
        });
        expect(out).toMatchObject({
            model: "claude-haiku",
            salary_usd: "12.50",
            salary_period: "hour",
            weekly_salary_usd: "500.00",
        });
    });

    it("clears with an empty amount and refuses nonsense before calling anything", async () => {
        const wf = fake({ SetSalary: { employee: { ...ivy, salaryUsd: "" } } });
        await org.setSalary(backends({ workforce: wf }), caller, "ivy", { salary_usd: "" });
        expect(wf.calls[0]!.request).toMatchObject({ salaryUsd: "", period: "" });
        for (const bad of [
            { salary_usd: "-5", salary_period: "hour" },
            { salary_usd: "0", salary_period: "year" },
            { salary_usd: "lots", salary_period: "year" },
            { salary_usd: "10", salary_period: "month" },
        ]) {
            await expect(
                org.setSalary(backends({ workforce: wf }), caller, "ivy", bad),
            ).rejects.toMatchObject({ status: 400 });
        }
        expect(wf.calls).toHaveLength(1);
    });
});

describe("model requests", () => {
    const pending = {
        requestId: "mr-1",
        employeeId: "ivy",
        fromModel: "claude-haiku",
        toModel: "claude-sonnet",
        reason: "Contracts",
        approverId: "sam",
        status: "MODEL_REQUEST_STATUS_PENDING",
    };

    it("lists by status and employee", async () => {
        const wf = fake({ ListModelRequests: { requests: [pending] } });
        const out = await org.listModelRequests(
            backends({ workforce: wf }),
            caller,
            new URLSearchParams("status=pending&employee=ivy"),
        );
        expect(wf.calls[0]!.request).toMatchObject({
            status: "MODEL_REQUEST_STATUS_PENDING",
            employeeId: "ivy",
        });
        expect(out.requests[0]).toMatchObject({
            id: "mr-1",
            to_model: "claude-sonnet",
            approver_id: "sam",
            status: "pending",
        });
        await expect(
            org.listModelRequests(backends(), caller, new URLSearchParams("status=maybe")),
        ).rejects.toMatchObject({ status: 400 });
    });

    it("lets the person decide, and shows the new version", async () => {
        const wf = fake({
            DecideModelRequest: {
                request: { ...pending, status: "MODEL_REQUEST_STATUS_APPROVED", newVersion: 3 },
                version: { version: 3, model: "claude-sonnet" },
            },
        });
        const out = await org.decideModelRequest(backends({ workforce: wf }), caller, "mr-1", {
            approved: true,
            note: "Fine",
        });
        expect(wf.calls[0]!.request).toMatchObject({ tenant: person, approved: true });
        expect(out.version).toEqual({ version: 3, model: "claude-sonnet" });
        await expect(
            org.decideModelRequest(backends(), caller, "mr-1", { approved: "yes" }),
        ).rejects.toMatchObject({ status: 400 });
    });
});

describe("weekly reviews", () => {
    it("starts a review with the key and reads it back", async () => {
        const talk = fake({
            StartWeeklyReview: { review: { reviewId: REVIEW, status: "collecting", people: 0 } },
            GetWeeklyReview: {
                review: {
                    reviewId: REVIEW,
                    status: "done",
                    people: 1,
                    standing: { payrollUsd: "500.00", recommended: { watch: 1 } },
                },
                reports: [
                    {
                        employeeId: "ivy",
                        name: "Ivy",
                        weeklySalaryUsd: "500.00",
                        finished: [{ taskId: "t-1", title: "Leads", status: "completed" }],
                        tokens: "1200",
                        modelCostUsd: "0.10",
                        caseSummary: "Leads.",
                        highlights: [{ taskId: "t-1", worth: "12 leads" }],
                        justified: "partly",
                        struck: 2,
                        recommendedBy: "sam",
                        recommendation: "watch",
                    },
                ],
            },
        });
        const started = await reviews.startReview(backends({ collaboration: talk }), caller, {
            value: "k-1",
        });
        expect(started).toMatchObject({ id: REVIEW, status: "collecting", standing: null });
        expect(talk.calls[0]!.request).toEqual({
            tenant: person,
            idempotencyKey: { value: "k-1" },
        });

        const got = await reviews.getReview(backends({ collaboration: talk }), caller, REVIEW);
        expect(got.review.standing).toMatchObject({
            payroll_usd: "500.00",
            recommended: { watch: 1 },
        });
        const r = got.reports[0]!;
        expect(r.facts.tokens).toBe(1200);
        expect(r.case).toMatchObject({ justified: "partly", struck: 2 });
        expect(r.recommendation).toMatchObject({ by: "sam", verdict: "watch" });
        expect(r.verdict).toBeNull();
    });

    it("records a verdict and refuses bad ones before calling anything", async () => {
        const talk = fake({
            DecideReport: { report: { employeeId: "ivy", verdict: "let_go" }, paused: true },
        });
        const out = await reviews.decideReport(
            backends({ collaboration: talk }),
            caller,
            REVIEW,
            "ivy",
            {
                verdict: "let_go",
                note: "No deals.",
            },
        );
        expect(out).toMatchObject({ paused: true, report: { verdict: "let_go" } });
        expect(talk.calls[0]!.request).toMatchObject({ reviewId: REVIEW, verdict: "let_go" });
        await expect(
            reviews.decideReport(backends(), caller, REVIEW, "ivy", { verdict: "fire" }),
        ).rejects.toMatchObject({ status: 400 });
        await expect(
            reviews.decideReport(backends(), caller, "not-a-uuid", "ivy", { verdict: "keep" }),
        ).rejects.toMatchObject({ status: 400 });
    });

    it("maps a review that is still being written to 409", async () => {
        const talk = fake({
            DecideReport: Object.assign(new Error("still being written"), {
                code: Code.FAILED_PRECONDITION,
                details: "still being written",
            }),
        });
        const res = await http.handle(async () =>
            http.json(
                await reviews.decideReport(
                    backends({ collaboration: talk }),
                    caller,
                    REVIEW,
                    "ivy",
                    {
                        verdict: "keep",
                    },
                ),
            ),
        );
        expect(res.status).toBe(409);
    });
});
