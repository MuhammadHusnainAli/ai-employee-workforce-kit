// Offboarding, deleting, the employee pop-up and model settings over fake backends.
import { describe, expect, it } from "vitest";
import type { Backends, Service } from "@/lib/api-client/grpc";
import * as http from "@/lib/api/http";
import * as models from "@/lib/api/models";
import * as people from "@/lib/api/people";

const TENANT = "0193a7c4-0000-7000-8000-00000000d3e0";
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
    title: "Sales Intern",
    status: "EMPLOYEE_STATUS_ACTIVE",
    managerId: "sam",
    departmentId: "sales",
    model: "claude-haiku",
    weeklySalaryUsd: "500.00",
    timeZone: "Asia/Karachi",
};

describe("offboarding and deleting", () => {
    it("offboards with a reason and says who was told", async () => {
        const wf = fake({
            OffboardEmployee: {
                employee: { ...ivy, status: "EMPLOYEE_STATUS_OFFBOARDED" },
                informed: ["max", "sam"],
                reportsMoved: [],
            },
        });
        const out = await people.offboard(backends({ workforce: wf }), caller, "ivy", {
            reason: "Moving on",
        });
        expect(wf.calls[0]).toEqual({
            method: "OffboardEmployee",
            request: { tenant: person, employeeId: "ivy", reason: "Moving on" },
        });
        expect(out.employee.status).toBe("offboarded");
        expect(out.informed).toEqual(["max", "sam"]);
    });

    it("deletes, and refuses a bad id before calling anything", async () => {
        const wf = fake();
        await people.remove(backends({ workforce: wf }), caller, "ivy");
        expect(wf.calls[0]).toEqual({
            method: "DeleteEmployee",
            request: { tenant: person, employeeId: "ivy" },
        });
        await expect(people.remove(backends(), caller, "Not Valid")).rejects.toMatchObject({
            status: 400,
        });
    });
});

describe("the employee pop-up", () => {
    it("gathers who they are, what they do now, their week and their last review", async () => {
        const now = { seconds: Math.floor(Date.now() / 1000), nanos: 0 };
        const wf = fake({
            GetEmployee: { employee: ivy },
            GetVersion: {
                version: {
                    version: 2,
                    role: "Qualifies leads.",
                    model: "claude-haiku",
                    toolGrants: [{ tool: "list_team" }],
                },
            },
            GetOrgChart: {
                employees: [
                    ivy,
                    { employeeId: "sam", name: "Sam", title: "Head of Sales", managerId: "cora" },
                    { employeeId: "cora", name: "Cora", isCoCeo: true },
                    { employeeId: "zoe", name: "Zoe", managerId: "ivy" },
                ],
                departments: [{ departmentId: "sales", name: "Sales" }],
            },
            ListModelRequests: { requests: [] },
        });
        const tasks = fake({
            ListTasks: {
                tasks: [
                    {
                        taskId: "t1",
                        title: "Call Acme",
                        status: "TASK_STATUS_RUNNING",
                        updatedAt: now,
                    },
                    {
                        taskId: "t2",
                        title: "Leads",
                        status: "TASK_STATUS_COMPLETED",
                        updatedAt: now,
                    },
                    {
                        taskId: "t3",
                        title: "Old",
                        status: "TASK_STATUS_FAILED",
                        updatedAt: { seconds: 1, nanos: 0 },
                    },
                ],
            },
        });
        const runs = fake({
            GetRun: {
                run: { runId: "t1", steps: 3, costUsd: "0.02", status: "RUN_STATUS_RUNNING" },
            },
            GetEmployeeUsage: { runs: 4, costUsd: "0.10", runSeconds: 5400 },
        });
        const talk = fake({
            ListWeeklyReviews: { reviews: [{ reviewId: "r1", status: "done" }] },
            GetWeeklyReview: {
                reports: [
                    {
                        employeeId: "ivy",
                        recommendation: "watch",
                        recommendedBy: "sam",
                        verdict: "keep",
                    },
                ],
            },
        });
        const p = await people.profile(
            backends({ workforce: wf, tasks, runs, collaboration: talk }),
            caller,
            "ivy",
        );
        expect(p.employee).toMatchObject({ time_zone: "Asia/Karachi", department: "Sales" });
        expect(p.manager).toEqual({ id: "sam", name: "Sam", title: "Head of Sales" });
        expect(p.co_ceo?.id).toBe("cora");
        expect(p.reports.map((r) => r.id)).toEqual(["zoe"]);
        expect(p.now).toEqual([
            expect.objectContaining({ task_id: "t1", status: "running", steps: 3 }),
        ]);
        expect(p.week).toMatchObject({ finished: 1, failed: 0, open: 1, runs: 4, hours: 1.5 });
        expect(p.last_review).toMatchObject({ recommendation: "watch", verdict: "keep" });
        expect(p.version?.tools).toEqual(["list_team"]);
    });

    it("still opens when the extras cannot be read", async () => {
        const down = Object.assign(new Error("unavailable"), { code: 14 });
        const p = await people.profile(
            backends({
                workforce: fake({
                    GetEmployee: { employee: ivy },
                    GetOrgChart: down,
                    GetVersion: down,
                }),
                tasks: fake({ ListTasks: down }),
                runs: fake({ GetEmployeeUsage: down }),
                collaboration: fake({ ListWeeklyReviews: down }),
            }),
            caller,
            "ivy",
        );
        expect(p.employee.name).toBe("Ivy");
        expect(p.now).toEqual([]);
        expect(p.last_review).toBeNull();
    });
});

describe("model settings", () => {
    it("adds a model with its secret and never returns it", async () => {
        const m = fake({
            AddModel: {
                model: {
                    name: "gpt-4o-azure",
                    provider: "PROVIDER_KIND_AZURE_AI_FOUNDRY",
                    providerModel: "gpt-4o",
                    keyHint: "ABCD",
                },
            },
        });
        const out = await models.addModel(backends({ models: m }), caller, {
            name: "gpt-4o-azure",
            provider: "azure_ai_foundry",
            provider_model: "gpt-4o",
            api_base: "https://acme.services.ai.azure.com/models",
            secret: "secret-key-ABCD",
        });
        expect(m.calls[0]!.request).toMatchObject({
            provider: "PROVIDER_KIND_AZURE_AI_FOUNDRY",
            secret: "secret-key-ABCD",
        });
        expect(out).toMatchObject({ provider: "azure_ai_foundry", key_hint: "ABCD" });
        expect(JSON.stringify(out)).not.toContain("secret-key");
        await expect(
            models.addModel(backends(), caller, {
                name: "x",
                provider: "bedrock",
                provider_model: "m",
                secret: "s",
            }),
        ).rejects.toMatchObject({ status: 400 });
    });

    it("tests and removes", async () => {
        const m = fake({ TestModel: { ok: false, error: "401 bad key", latencyMs: 80 } });
        const t = await models.testModel(backends({ models: m }), caller, "gpt-4o-azure");
        expect(t).toEqual({ ok: false, reply: "", error: "401 bad key", latency_ms: 80 });
        await models.removeModel(backends({ models: m }), caller, "gpt-4o-azure");
        expect(m.calls[1]!.method).toBe("RemoveModel");
    });
});
