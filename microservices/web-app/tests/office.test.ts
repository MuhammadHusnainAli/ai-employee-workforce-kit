// The office floor: the layout, the walking routes and who is where.
import { describe, expect, it } from "vitest";
import { DEMO_BEAT_MS, DEMO_DEPARTMENTS, DEMO_PEOPLE, demoFrame } from "@/components/office-demo";
import {
    type FloorConversation,
    type FloorPerson,
    type FloorTask,
    HANDOFF_MS,
    deriveScene,
    layoutFloor,
    route,
    simplify,
    spot,
} from "@/components/office-plan";

const NOW = Date.parse("2026-11-27T12:00:00Z");
const ago = (ms: number) => new Date(NOW - ms).toISOString();

const p = (id: string, department_id: string | null, extra: Partial<FloorPerson> = {}) => ({
    id,
    name: id.charAt(0).toUpperCase() + id.slice(1),
    title: "",
    department_id,
    is_co_ceo: false,
    status: "active",
    ...extra,
});

const PEOPLE: FloorPerson[] = [
    p("ava", null, { is_co_ceo: true }),
    p("lena", "sales"),
    p("omar", "sales"),
    p("theo", "eng"),
    p("maya", "eng"),
    p("kai", "eng"),
    p("zara", "eng"),
    p("gone", "eng", { status: "offboarded" }),
];
const DEPTS = [
    { id: "sales", name: "Sales" },
    { id: "eng", name: "Engineering" },
];

const talk = (
    id: string,
    kind: string,
    members: string[],
    extra: Partial<FloorConversation> = {},
): FloorConversation => ({
    id,
    kind,
    topic: "topic",
    status: "open",
    started_by: members[0] ?? "",
    participants: members.map((m) => ({ id: m, kind: m === "maria" ? "person" : "employee" })),
    last_message: "hello",
    last_author: members[0] ?? null,
    updated_at: ago(10_000),
    ...extra,
});

const scene = (conversations: FloorConversation[], tasks: FloorTask[] = []) =>
    deriveScene({ people: PEOPLE, conversations, tasks, now: NOW });

describe("layoutFloor", () => {
    const plan = layoutFloor(PEOPLE, DEPTS);

    it("gives every person a desk in their department's room, leadership first", () => {
        expect(plan.rooms.map((r) => r.name)).toEqual([
            "Leadership",
            "Sales",
            "Engineering",
            "Meeting room",
        ]);
        expect(plan.desks.get("ava")?.room).toBe("leadership");
        expect(plan.desks.get("maya")?.room).toBe("eng");
        expect(plan.desks.size).toBe(PEOPLE.length);
    });

    it("keeps every desk inside its room and inside the floor", () => {
        for (const d of plan.desks.values()) {
            const r = plan.rooms.find((x) => x.id === d.room)!;
            expect(d.x).toBeGreaterThanOrEqual(r.x);
            expect(d.y).toBeGreaterThanOrEqual(r.y);
            expect(d.seat.x).toBeLessThan(r.x + r.w);
            expect(d.aisleY).toBeLessThan(r.y + r.h);
        }
        for (const r of plan.rooms) {
            expect(r.x + r.w).toBeLessThanOrEqual(plan.width);
            expect(r.corridorY).toBeLessThanOrEqual(plan.height);
        }
    });

    it("puts people of an unknown department with leadership", () => {
        const plan2 = layoutFloor([p("x", "nowhere")], DEPTS);
        expect(plan2.desks.get("x")?.room).toBe("leadership");
    });

    it("still has a meeting room when nobody works here", () => {
        const empty = layoutFloor([], []);
        expect(empty.rooms).toHaveLength(1);
        expect(empty.seats.length).toBeGreaterThan(0);
    });
});

describe("route", () => {
    const plan = layoutFloor(PEOPLE, DEPTS);
    const desk = (id: string) => spot(plan, id, { kind: "desk" })!;

    const rightAngles = (pts: { x: number; y: number }[]) =>
        pts.every((q, i) => i === 0 || q.x === pts[i - 1]?.x || q.y === pts[i - 1]?.y);

    it("walks between rooms along aisles and corridors, never diagonally", () => {
        const pairs: [string, string][] = [
            ["ava", "zara"],
            ["omar", "kai"],
            ["zara", "ava"],
        ];
        for (const [a, b] of pairs) {
            const visit = spot(plan, a, { kind: "visit", host: b, slot: 0 })!;
            const pts = route(plan, desk(a), visit);
            expect(pts[0]).toEqual(desk(a).point);
            expect(pts.at(-1)).toEqual(visit.point);
            expect(rightAngles(pts)).toBe(true);
        }
    });

    it("stays inside the room for a colleague in the same room", () => {
        const pts = route(
            plan,
            desk("maya"),
            spot(plan, "maya", { kind: "visit", host: "kai", slot: 0 })!,
        );
        const eng = plan.rooms.find((r) => r.id === "eng")!;
        for (const q of pts) expect(q.y).toBeLessThan(eng.y + eng.h);
        expect(rightAngles(pts)).toBe(true);
    });

    it("walks to a meeting seat and back the same way", () => {
        const seat = spot(plan, "omar", { kind: "meeting", seat: 0 })!;
        const there = route(plan, desk("omar"), seat);
        const back = route(plan, seat, desk("omar"));
        expect(back).toEqual([...there].reverse());
    });

    it("simplify drops duplicates and straight-run midpoints", () => {
        expect(
            simplify([
                { x: 0, y: 0 },
                { x: 0, y: 0 },
                { x: 0, y: 5 },
                { x: 0, y: 9 },
                { x: 4, y: 9 },
            ]),
        ).toEqual([
            { x: 0, y: 0 },
            { x: 0, y: 9 },
            { x: 4, y: 9 },
        ]);
    });
});

describe("deriveScene", () => {
    it("keeps everyone at their desk when nothing is happening, and skips the offboarded", () => {
        const s = scene([]);
        expect(Object.values(s.places).every((x) => x.kind === "desk")).toBe(true);
        expect(s.places.gone).toBeUndefined();
        expect(s.talks).toEqual([]);
    });

    it("sends the one who started a call to the other's desk", () => {
        const s = scene([talk("c1", "call", ["lena", "omar"])]);
        expect(s.places.lena).toEqual({ kind: "visit", host: "omar", slot: 0 });
        expect(s.places.omar).toEqual({ kind: "desk" });
        expect(s.talks[0]).toMatchObject({ visitor: "lena", host: "omar", speaker: "lena" });
    });

    it("ignores closed and stale conversations", () => {
        const s = scene([
            talk("c1", "call", ["lena", "omar"], { status: "closed" }),
            talk("c2", "direct", ["kai", "maya"], { updated_at: ago(10 * 60_000) }),
        ]);
        expect(Object.values(s.places).every((x) => x.kind === "desk")).toBe(true);
    });

    it("puts a standup in the meeting room before any call", () => {
        const s = scene([
            talk("c1", "call", ["theo", "omar"], { updated_at: ago(1_000) }),
            talk("st", "standup", ["theo", "maya", "kai"]),
        ]);
        expect(s.places.theo).toEqual({ kind: "meeting", seat: 0 });
        expect(s.places.kai).toEqual({ kind: "meeting", seat: 2 });
        // Theo is in the meeting, so Theo cannot walk to Omar.
        expect(s.places.omar).toEqual({ kind: "desk" });
        expect(s.talks.map((t) => t.kind)).toEqual(["standup"]);
    });

    it("lets one person be in one place only: the newest conversation wins", () => {
        const s = scene([
            talk("old", "call", ["lena", "omar"], { updated_at: ago(60_000) }),
            talk("new", "direct", ["lena", "kai"], { updated_at: ago(1_000) }),
        ]);
        expect(s.places.lena).toEqual({ kind: "visit", host: "kai", slot: 0 });
        expect(s.talks.map((t) => t.key)).toEqual(["new"]);
    });

    it("gives several visitors to one desk different spots", () => {
        const s = scene([talk("c", "call", ["lena", "omar", "zara"])]);
        expect(s.places.lena).toEqual({ kind: "visit", host: "omar", slot: 0 });
        expect(s.places.zara).toEqual({ kind: "visit", host: "omar", slot: 1 });
    });

    it("does not walk anyone for a chat with you, but lists it", () => {
        const s = scene([
            talk("c", "direct", ["maria", "kai"], { started_by: "maria", last_author: "maria" }),
        ]);
        expect(s.places.kai).toEqual({ kind: "desk" });
        expect(s.talks[0]).toMatchObject({ kind: "you", host: "kai", speaker: null });
    });

    it("walks the manager over to hand a fresh task down, and stops after a while", () => {
        const task = (created: number): FloorTask => ({
            id: "t1",
            employee_id: "omar",
            title: "Call Acme",
            status: "queued",
            created_at: ago(created),
            delegated_by: "lena",
        });
        expect(scene([], [task(5_000)]).places.lena).toEqual({
            kind: "visit",
            host: "omar",
            slot: 0,
        });
        expect(scene([], [task(HANDOFF_MS + 1_000)]).places.lena).toEqual({ kind: "desk" });
    });

    it("lights desks: waiting beats working, paused beats both", () => {
        const people = [...PEOPLE, p("ben", "sales", { status: "paused" })];
        const s = deriveScene({
            people,
            conversations: [],
            now: NOW,
            tasks: [
                { id: "1", employee_id: "kai", title: "a", status: "running", created_at: null },
                {
                    id: "2",
                    employee_id: "kai",
                    title: "b",
                    status: "waiting_human",
                    created_at: null,
                },
                { id: "3", employee_id: "maya", title: "c", status: "running", created_at: null },
                { id: "4", employee_id: "ben", title: "d", status: "running", created_at: null },
            ],
        });
        expect(s.state).toMatchObject({
            kai: "waiting",
            maya: "working",
            ben: "paused",
            omar: "idle",
        });
        expect(s.doing.kai).toBe("b");
    });
});

describe("demo", () => {
    it("always has something happening, and every walker reaches a real desk", () => {
        const plan = layoutFloor(DEMO_PEOPLE, DEMO_DEPARTMENTS);
        for (let beat = 0; beat < 30; beat++) {
            const now = beat * DEMO_BEAT_MS;
            const s = deriveScene({ people: DEMO_PEOPLE, ...demoFrame(now), now });
            expect(s.talks.length).toBeGreaterThan(0);
            for (const person of DEMO_PEOPLE) {
                const place = s.places[person.id];
                expect(place).toBeDefined();
                expect(spot(plan, person.id, place!)).not.toBeNull();
            }
        }
    });
});
