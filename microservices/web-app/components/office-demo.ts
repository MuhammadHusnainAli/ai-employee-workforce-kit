// A made-up company for the office floor's demo mode: what the floor looks like when employees
// talk, hand work over and meet, without the local stack running. Nothing here calls the API.

import type { FloorConversation, FloorDepartment, FloorPerson, FloorTask } from "./office-plan";

const person = (
    id: string,
    name: string,
    title: string,
    department_id: string | null,
    extra: Partial<FloorPerson> = {},
): FloorPerson => ({
    id,
    name,
    title,
    department_id,
    is_co_ceo: false,
    status: "active",
    ...extra,
});

export const DEMO_DEPARTMENTS: FloorDepartment[] = [
    { id: "sales", name: "Sales" },
    { id: "eng", name: "Engineering" },
    { id: "ops", name: "Operations" },
];

export const DEMO_PEOPLE: FloorPerson[] = [
    person("ava", "Ava Stone", "Co-CEO", null, { is_co_ceo: true }),
    person("noah", "Noah Reyes", "Chief of Staff", null),
    person("lena", "Lena Park", "Head of Sales", "sales"),
    person("omar", "Omar Haddad", "Account Executive", "sales"),
    person("iris", "Iris Kent", "SDR", "sales"),
    person("theo", "Theo Lang", "Head of Engineering", "eng"),
    person("maya", "Maya Ortiz", "Backend Engineer", "eng"),
    person("kai", "Kai Brennan", "Frontend Engineer", "eng"),
    person("zara", "Zara Quinn", "QA Engineer", "eng"),
    person("ruth", "Ruth Adler", "Operations Lead", "ops"),
    person("ben", "Ben Osei", "Finance Analyst", "ops", { status: "paused" }),
];

type Beat =
    | { kind: "call" | "direct"; from: string; to: string; lines: [string, string] }
    | { kind: "handoff"; from: string; to: string; title: string }
    | { kind: "standup"; members: string[]; lines: string[] };

/** One beat starts every few seconds; each lasts two beats, so talks overlap. */
const SCRIPT: Beat[] = [
    { kind: "handoff", from: "ava", to: "lena", title: "Book ten demos with logistics firms" },
    {
        kind: "call",
        from: "lena",
        to: "omar",
        lines: ["Can you take the Northwind lead?", "On it, I'll send a deck today."],
    },
    {
        kind: "direct",
        from: "kai",
        to: "maya",
        lines: ["Is the /quotes endpoint paged?", "Yes, cursor in the response."],
    },
    { kind: "handoff", from: "theo", to: "zara", title: "Regression pass on checkout" },
    {
        kind: "call",
        from: "iris",
        to: "lena",
        lines: ["Three replies from the outreach.", "Great, book them with Omar."],
    },
    {
        kind: "standup",
        members: ["theo", "maya", "kai", "zara"],
        lines: ["Yesterday: shipped paging.", "Today: checkout tests."],
    },
    {
        kind: "direct",
        from: "ruth",
        to: "noah",
        lines: ["Vendor invoice needs a sign-off.", "Sending it to Ava now."],
    },
    {
        kind: "call",
        from: "noah",
        to: "ava",
        lines: ["Invoice for $4,200, within budget.", "Approved."],
    },
    { kind: "handoff", from: "lena", to: "iris", title: "Follow up with Acme Freight" },
    {
        kind: "direct",
        from: "zara",
        to: "kai",
        lines: ["Checkout button overlaps on mobile.", "Fixing it, give me ten."],
    },
    {
        kind: "call",
        from: "maya",
        to: "theo",
        lines: ["Should we cache rate lookups?", "Yes, five minutes is fine."],
    },
    {
        kind: "direct",
        from: "omar",
        to: "ruth",
        lines: ["Need a contract template.", "Shared it in your inbox."],
    },
];

export const DEMO_BEAT_MS = 6_000;

const iso = (t: number) => new Date(t).toISOString();

/** The demo company at time `now`, as the API would return it. */
export function demoFrame(now: number): {
    conversations: FloorConversation[];
    tasks: FloorTask[];
} {
    const tick = Math.floor(now / DEMO_BEAT_MS);
    const conversations: FloorConversation[] = [];
    const tasks: FloorTask[] = [];
    for (const age of [0, 1]) {
        const n = tick - age;
        const beat = SCRIPT[((n % SCRIPT.length) + SCRIPT.length) % SCRIPT.length]!;
        const id = `demo-${n}`;
        const startedAt = n * DEMO_BEAT_MS;
        if (beat.kind === "handoff") {
            tasks.push({
                id,
                employee_id: beat.to,
                title: beat.title,
                status: "queued",
                created_at: iso(startedAt),
                delegated_by: beat.from,
            });
            continue;
        }
        if (beat.kind === "standup") {
            conversations.push({
                id,
                kind: "standup",
                topic: "Engineering standup",
                status: "open",
                participants: beat.members.map((m) => ({ id: m, kind: "employee" })),
                last_message: beat.lines[age] ?? null,
                last_author: beat.members[age] ?? null,
                updated_at: iso(now),
            });
            continue;
        }
        conversations.push({
            id,
            kind: beat.kind,
            topic: beat.lines[0],
            status: "open",
            started_by: beat.from,
            participants: [
                { id: beat.from, kind: "employee" },
                { id: beat.to, kind: "employee" },
            ],
            last_message: beat.lines[age] ?? null,
            last_author: age === 0 ? beat.from : beat.to,
            updated_at: iso(Math.max(startedAt, now - 1000)),
        });
    }
    // A few people are busy at their desks; one is waiting for you.
    const workers = ["maya", "omar", "kai", "ruth", "zara", "iris"];
    workers.forEach((w, i) => {
        if ((tick + i) % 3 !== 0) {
            tasks.push({
                id: `work-${w}`,
                employee_id: w,
                title: "Working on the current sprint",
                status: "running",
                created_at: iso(now - 600_000),
            });
        }
    });
    tasks.push({
        id: "wait-noah",
        employee_id: "noah",
        title: "Approve the Q4 hiring plan",
        status: "waiting_human",
        created_at: iso(now - 900_000),
    });
    return { conversations, tasks };
}
