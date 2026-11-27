// The office floor, without React: where every room, desk and meeting seat is, how an agent walks
// from one place to another along the aisles, and who is where right now (at their desk, at a
// colleague's desk to talk, or in the meeting room for a standup).
//
// Units are SVG user units. Rooms sit on a grid with corridors between them; inside a room an
// agent walks down to the aisle under its desk row, across to the room's left aisle, and out of
// the door at the bottom left. Paths only ever turn at right angles, so nobody walks through a
// desk.

export interface FloorPerson {
    id: string;
    name: string;
    title: string;
    department_id: string | null;
    is_co_ceo: boolean;
    status: string;
}

export interface FloorDepartment {
    id: string;
    name: string;
}

export interface FloorConversation {
    id: string;
    kind: string;
    topic: string;
    status: string;
    started_by?: string;
    participants: { id: string; kind: string }[];
    last_message: string | null;
    last_author: string | null;
    updated_at: string | null;
}

export interface FloorTask {
    id: string;
    employee_id: string;
    title: string;
    status: string;
    created_at: string | null;
    delegated_by?: string | null;
}

export interface Point {
    x: number;
    y: number;
}

export interface Desk {
    employee: string;
    room: string;
    /** Top-left of the desk cell. */
    x: number;
    y: number;
    /** Where the employee sits. */
    seat: Point;
    /** The aisle under this desk row. */
    aisleY: number;
}

export interface Room {
    id: string;
    name: string;
    meeting: boolean;
    x: number;
    y: number;
    w: number;
    h: number;
    /** The x of the aisle along the room's left wall; the door is at its bottom. */
    aisleX: number;
    /** The corridor under this row of rooms. */
    corridorY: number;
    /** Meeting room only: the table. */
    table?: { x: number; y: number; w: number; h: number };
}

export interface Plan {
    width: number;
    height: number;
    rooms: Room[];
    desks: Map<string, Desk>;
    /** Meeting room seats, in order. */
    seats: { point: Point; aisleY: number }[];
    /** The x of every vertical corridor (the gaps between room columns). */
    gapsX: number[];
}

export const CELL_W = 110;
export const CELL_H = 96;
const DESKS_PER_ROW = 3;
const ROOM_PAD = 20;
const ROOM_HEAD = 44;
const ROOM_FOOT = 16;
const GAP = 56;
const ROOM_W = DESKS_PER_ROW * CELL_W + 2 * ROOM_PAD;
const MEETING_SEATS_PER_SIDE = 5;
export const MEETING_ROOM = "meeting-room";
const LEADERSHIP = "leadership";

/** Rooms in reading order: leadership first, then departments, then the meeting room. */
export function layoutFloor(people: FloorPerson[], departments: FloorDepartment[]): Plan {
    const known = new Set(departments.map((d) => d.id));
    const groups: { id: string; name: string; members: FloorPerson[] }[] = [];
    const lead = people.filter(
        (p) => p.is_co_ceo || !p.department_id || !known.has(p.department_id),
    );
    if (lead.length) groups.push({ id: LEADERSHIP, name: "Leadership", members: lead });
    for (const d of departments) {
        const members = people.filter((p) => !p.is_co_ceo && p.department_id === d.id);
        if (members.length) groups.push({ id: d.id, name: d.name, members });
    }

    const count = groups.length + 1; // plus the meeting room
    // Two columns keep desks readable; a big company spreads to three.
    const cols = count >= 7 ? 3 : count >= 2 ? 2 : 1;
    const gapsX = Array.from({ length: cols + 1 }, (_, c) => c * (ROOM_W + GAP) + GAP / 2);
    const width = cols * ROOM_W + (cols + 1) * GAP;

    const heights = groups.map(
        (g) => ROOM_HEAD + Math.ceil(g.members.length / DESKS_PER_ROW) * CELL_H + ROOM_FOOT,
    );
    const meetingH = ROOM_HEAD + 150;
    heights.push(meetingH);

    const rooms: Room[] = [];
    const desks = new Map<string, Desk>();
    let y = GAP / 2;
    for (let row = 0; row * cols < count; row++) {
        const idx = Array.from({ length: cols }, (_, c) => row * cols + c).filter((i) => i < count);
        const rowH = Math.max(...idx.map((i) => heights[i] ?? 0));
        const corridorY = y + rowH + GAP / 2;
        for (const i of idx) {
            const c = i % cols;
            const x = GAP + c * (ROOM_W + GAP);
            const aisleX = x + ROOM_PAD / 2 + 2;
            const g = groups[i];
            if (g) {
                rooms.push({
                    id: g.id,
                    name: g.name,
                    meeting: false,
                    x,
                    y,
                    w: ROOM_W,
                    h: rowH,
                    aisleX,
                    corridorY,
                });
                g.members.forEach((p, n) => {
                    const cx = x + ROOM_PAD + (n % DESKS_PER_ROW) * CELL_W;
                    const cy = y + ROOM_HEAD + Math.floor(n / DESKS_PER_ROW) * CELL_H;
                    desks.set(p.id, {
                        employee: p.id,
                        room: g.id,
                        x: cx,
                        y: cy,
                        seat: { x: cx + CELL_W / 2, y: cy + 60 },
                        aisleY: cy + CELL_H - 8,
                    });
                });
            } else {
                const table = { x: x + 50, y: y + ROOM_HEAD + 52, w: ROOM_W - 80, h: 40 };
                rooms.push({
                    id: MEETING_ROOM,
                    name: "Meeting room",
                    meeting: true,
                    x,
                    y,
                    w: ROOM_W,
                    h: rowH,
                    aisleX,
                    corridorY,
                    table,
                });
            }
        }
        y += rowH + GAP;
    }

    const meeting = rooms.find((r) => r.meeting)!;
    const t = meeting.table!;
    const seats: Plan["seats"] = [];
    const step = t.w / MEETING_SEATS_PER_SIDE;
    for (let s = 0; s < MEETING_SEATS_PER_SIDE; s++) {
        const sx = t.x + step * (s + 0.5);
        seats.push({ point: { x: sx, y: t.y - 14 }, aisleY: t.y - 36 });
        seats.push({ point: { x: sx, y: t.y + t.h + 14 }, aisleY: t.y + t.h + 36 });
    }
    return { width, height: y - GAP / 2, rooms, desks, seats, gapsX };
}

/** Where someone is: at their desk, beside a colleague's desk, or in a meeting seat. */
export type Place =
    | { kind: "desk" }
    | { kind: "visit"; host: string; slot: number }
    | { kind: "meeting"; seat: number };

export const placeKey = (p: Place) =>
    p.kind === "desk"
        ? "desk"
        : p.kind === "visit"
          ? `visit:${p.host}:${p.slot}`
          : `meeting:${p.seat}`;

interface Spot {
    point: Point;
    aisleY: number;
    room: Room;
}

const VISIT_OFFSETS: Point[] = [
    { x: 30, y: 2 },
    { x: -30, y: 2 },
    { x: 0, y: 26 },
    { x: 44, y: 24 },
];

/** The point a person stands or sits at for a place, or null if the plan does not know them. */
export function spot(plan: Plan, who: string, place: Place): Spot | null {
    const roomOf = (id: string) => plan.rooms.find((r) => r.id === id)!;
    if (place.kind === "meeting") {
        const room = plan.rooms.find((r) => r.meeting)!;
        const n = plan.seats.length;
        const s = plan.seats[place.seat % n]!; // a plan always has meeting seats
        // More people than seats stand behind the first ones.
        const extra = Math.floor(place.seat / n);
        const dy = extra === 0 ? 0 : (place.seat % 2 === 0 ? -1 : 1) * 14 * extra;
        return { point: { x: s.point.x + extra * 8, y: s.point.y + dy }, aisleY: s.aisleY, room };
    }
    const desk = plan.desks.get(place.kind === "desk" ? who : place.host);
    if (!desk) return null;
    if (place.kind === "desk")
        return { point: desk.seat, aisleY: desk.aisleY, room: roomOf(desk.room) };
    const o = VISIT_OFFSETS[place.slot % VISIT_OFFSETS.length]!;
    return {
        point: { x: desk.seat.x + o.x, y: desk.seat.y + o.y },
        aisleY: desk.aisleY,
        room: roomOf(desk.room),
    };
}

/** The walk from one spot to another: right-angle segments along aisles and corridors. */
export function route(plan: Plan, from: Spot, to: Spot): Point[] {
    const pts: Point[] = [from.point, { x: from.point.x, y: from.aisleY }];
    const a = from.room;
    const b = to.room;
    pts.push({ x: a.aisleX, y: from.aisleY });
    if (a.id !== b.id) {
        pts.push({ x: a.aisleX, y: a.corridorY });
        if (a.corridorY !== b.corridorY) {
            let gx = plan.gapsX[0] ?? 0;
            for (const g of plan.gapsX) {
                if (
                    Math.abs(a.aisleX - g) + Math.abs(b.aisleX - g) <
                    Math.abs(a.aisleX - gx) + Math.abs(b.aisleX - gx)
                ) {
                    gx = g;
                }
            }
            pts.push({ x: gx, y: a.corridorY }, { x: gx, y: b.corridorY });
        }
        pts.push({ x: b.aisleX, y: b.corridorY });
    }
    pts.push({ x: b.aisleX, y: to.aisleY }, { x: to.point.x, y: to.aisleY }, to.point);
    return simplify(pts);
}

/** Drop repeated points and the middle of straight runs. */
export function simplify(pts: Point[]): Point[] {
    const out: Point[] = [];
    for (const p of pts) {
        const last = out[out.length - 1];
        if (last && last.x === p.x && last.y === p.y) continue;
        const prev = out[out.length - 2];
        if (prev && last) {
            const sameX = prev.x === last.x && last.x === p.x;
            const sameY = prev.y === last.y && last.y === p.y;
            if (sameX || sameY) out.pop();
        }
        out.push(p);
    }
    return out;
}

export function pathLength(pts: Point[]): number {
    let len = 0;
    let prev: Point | undefined;
    for (const p of pts) {
        if (prev) len += Math.hypot(p.x - prev.x, p.y - prev.y);
        prev = p;
    }
    return len;
}

// ---- who is where --------------------------------------------------------------------------

export type DeskState = "working" | "waiting" | "idle" | "paused";

export interface Talk {
    key: string;
    kind: "call" | "direct" | "standup" | "handoff" | "you";
    /** The one who walked over (null when nobody walks: a standup or a chat with you). */
    visitor: string | null;
    /** Whose desk it happens at (null for a standup). */
    host: string | null;
    members: string[];
    text: string;
    /** Who said `text` last (shown as their speech bubble). */
    speaker: string | null;
    href: string;
}

export interface Scene {
    state: Record<string, DeskState>;
    /** What a working or waiting employee is on. */
    doing: Record<string, string>;
    places: Record<string, Place>;
    talks: Talk[];
}

/** A conversation counts as happening if it is open and moved in the last five minutes. */
export const ACTIVE_MS = 5 * 60_000;
/** A hand-over walk lasts this long after the delegated task is created. */
export const HANDOFF_MS = 45_000;

const ms = (iso: string | null) => (iso ? new Date(iso).getTime() : 0);

export function deriveScene(input: {
    people: FloorPerson[];
    conversations: FloorConversation[];
    tasks: FloorTask[];
    now: number;
}): Scene {
    const floor = new Set(input.people.filter((p) => p.status !== "offboarded").map((p) => p.id));
    const state: Record<string, DeskState> = {};
    const doing: Record<string, string> = {};
    for (const p of input.people) {
        if (!floor.has(p.id)) continue;
        state[p.id] = p.status === "paused" ? "paused" : "idle";
    }
    for (const t of input.tasks) {
        if (!floor.has(t.employee_id) || state[t.employee_id] === "paused") continue;
        if (t.status === "waiting_human") {
            state[t.employee_id] = "waiting";
            doing[t.employee_id] = t.title;
        } else if (t.status === "running" && state[t.employee_id] !== "waiting") {
            state[t.employee_id] = "working";
            doing[t.employee_id] = t.title;
        }
    }

    const places: Record<string, Place> = {};
    const talks: Talk[] = [];
    const slots: Record<string, number> = {};
    const busy = (id: string) => places[id] !== undefined;
    const visit = (visitor: string, host: string) => {
        const slot = slots[host] ?? 0;
        slots[host] = slot + 1;
        places[visitor] = { kind: "visit", host, slot };
    };

    const live = input.conversations
        .filter((c) => c.status === "open" && input.now - ms(c.updated_at) <= ACTIVE_MS)
        .sort((x, y) => ms(y.updated_at) - ms(x.updated_at));

    // Standups first: everyone in one goes to the meeting room.
    let seat = 0;
    for (const c of live.filter((c) => c.kind === "standup")) {
        const members = c.participants
            .filter((p) => p.kind !== "person" && floor.has(p.id) && !busy(p.id))
            .map((p) => p.id);
        for (const m of members) places[m] = { kind: "meeting", seat: seat++ };
        if (members.length) {
            talks.push({
                key: c.id,
                kind: "standup",
                visitor: null,
                host: null,
                members,
                text: c.last_message ?? c.topic,
                speaker: c.last_author && members.includes(c.last_author) ? c.last_author : null,
                href: `/standups/${c.id}`,
            });
        }
    }

    // Calls and messages between employees: the one who started it walks over.
    for (const c of live.filter((c) => c.kind === "call" || c.kind === "direct")) {
        const emps = c.participants
            .filter((p) => p.kind !== "person" && floor.has(p.id))
            .map((p) => p.id);
        const kind = c.kind as "call" | "direct";
        const text = c.last_message ?? c.topic;
        const [first, second] = emps;
        if (first === undefined) continue;
        if (second === undefined) {
            talks.push({
                key: c.id,
                kind: "you",
                visitor: null,
                host: first,
                members: emps,
                text,
                speaker: c.last_author === first ? first : null,
                href: `/conversations/${c.id}`,
            });
            continue;
        }
        const starter = c.started_by && emps.includes(c.started_by) ? c.started_by : first;
        const host = emps.find((e) => e !== starter && !busy(e)) ?? null;
        if (!host || busy(starter)) continue;
        const members = [starter, host];
        visit(starter, host);
        for (const e of emps) {
            if (!members.includes(e) && !busy(e)) {
                visit(e, host);
                members.push(e);
            }
        }
        places[host] = { kind: "desk" };
        talks.push({
            key: c.id,
            kind,
            visitor: starter,
            host,
            members,
            text,
            speaker: c.last_author && members.includes(c.last_author) ? c.last_author : null,
            href: `/conversations/${c.id}`,
        });
    }

    // Fresh delegations: the manager walks over to hand the task over.
    const handoffs = input.tasks
        .filter(
            (t) =>
                t.delegated_by &&
                (t.status === "queued" || t.status === "running") &&
                input.now - ms(t.created_at) <= HANDOFF_MS,
        )
        .sort((x, y) => ms(y.created_at) - ms(x.created_at));
    for (const t of handoffs) {
        const from = t.delegated_by!;
        const to = t.employee_id;
        if (from === to || !floor.has(from) || !floor.has(to) || busy(from)) continue;
        if (places[to] && places[to].kind !== "desk") continue;
        visit(from, to);
        places[to] = { kind: "desk" };
        talks.push({
            key: `handoff:${t.id}`,
            kind: "handoff",
            visitor: from,
            host: to,
            members: [from, to],
            text: `Over to you: ${t.title}`,
            speaker: from,
            href: `/tasks/${t.id}`,
        });
    }

    for (const id of floor) if (!places[id]) places[id] = { kind: "desk" };
    return { state, doing, places, talks };
}
