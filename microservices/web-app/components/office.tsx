"use client";
// The office: one screen with every employee at their desk. When one needs another, you watch
// their agent get up, walk the aisles to the colleague's desk and talk; a standup sends everyone
// to the meeting room; a manager walks over to hand a task down. Click a desk to open the person.

import Link from "next/link";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { ErrorLine, initialsOf, toneFor } from "./bits";
import { useTaskEvents } from "./live";
import { DEMO_BEAT_MS, DEMO_DEPARTMENTS, DEMO_PEOPLE, demoFrame } from "./office-demo";
import {
    CELL_H,
    CELL_W,
    type DeskState,
    type FloorConversation,
    type FloorDepartment,
    type FloorPerson,
    type FloorTask,
    type Place,
    type Plan,
    type Talk,
    deriveScene,
    layoutFloor,
    pathLength,
    placeKey,
    route,
    spot,
} from "./office-plan";
import { EmployeePopup } from "./profile";

export interface OfficeOrg {
    people: FloorPerson[];
    departments: FloorDepartment[];
}

const POLL_MS = 3_000;
const ORG_POLL_MS = 20_000;
/** Walking speed in floor units per second, and the longest walk. */
const SPEED = 260;
const MAX_WALK_MS = 4_500;

const STATE_TEXT: Record<DeskState, string> = {
    working: "Working",
    waiting: "Waiting for you",
    idle: "Free",
    paused: "Paused",
};

const TALK_TEXT: Record<Talk["kind"], string> = {
    call: "Call",
    direct: "Message",
    standup: "Standup",
    handoff: "Hand-over",
    you: "With you",
};

function useReducedMotion(): boolean {
    const [reduced, setReduced] = useState(false);
    useEffect(() => {
        const m = window.matchMedia("(prefers-reduced-motion: reduce)");
        setReduced(m.matches);
        const on = () => setReduced(m.matches);
        m.addEventListener("change", on);
        return () => m.removeEventListener("change", on);
    }, []);
    return reduced;
}

const at = (x: number, y: number) => `translate(${x}px, ${y}px)`;

/** A short line for a speech bubble. */
function clip(text: string, max = 34): string {
    const t = text.replace(/\s+/g, " ").trim();
    return t.length > max ? `${t.slice(0, max - 1).trimEnd()}...` : t;
}

/** One small agent. It walks the aisles whenever its place changes, one walk at a time. */
function Agent({
    plan,
    person,
    place,
    say,
    reduced,
}: {
    plan: Plan;
    person: FloorPerson;
    place: Place;
    say: string | null;
    reduced: boolean;
}) {
    const g = useRef<SVGGElement>(null);
    const planRef = useRef(plan);
    planRef.current = plan;
    const now = useRef<{ key: string; x: number; y: number; spot: ReturnType<typeof spot> } | null>(
        null,
    );
    const want = useRef<typeof now.current>(null);
    const walk = useRef<Animation | null>(null);
    const [moving, setMoving] = useState(false);

    const step = useCallback(() => {
        const el = g.current;
        const target = want.current;
        if (!el || !target?.spot || walk.current) return;
        const cur = now.current;
        const settle = () => {
            el.style.transform = at(target.x, target.y);
            now.current = target;
        };
        if (!cur?.spot || reduced || !el.animate) return settle();
        if (cur.key === target.key) {
            if (cur.x !== target.x || cur.y !== target.y) settle();
            return;
        }
        const pts = route(planRef.current, cur.spot, target.spot);
        const len = pathLength(pts);
        if (len === 0) return settle();
        let run = 0;
        let prev = pts[0]!;
        const frames = pts.map((p) => {
            run += Math.hypot(p.x - prev.x, p.y - prev.y);
            prev = p;
            return { transform: at(p.x, p.y), offset: run / len };
        });
        const duration = Math.min(MAX_WALK_MS, Math.max(500, (len / SPEED) * 1000));
        const anim = el.animate(frames, { duration, easing: "linear", fill: "forwards" });
        walk.current = anim;
        setMoving(true);
        anim.onfinish = () => {
            settle();
            anim.cancel();
            walk.current = null;
            setMoving(false);
            step(); // the place may have changed again while walking
        };
    }, [reduced]);

    const key = placeKey(place);
    const target = spot(plan, person.id, place);
    useLayoutEffect(() => {
        if (!target) return;
        want.current = { key, x: target.point.x, y: target.point.y, spot: target };
        step();
    });
    useEffect(() => () => walk.current?.cancel(), []);

    if (!target) return null;
    const seated = place.kind !== "visit" && !moving;
    const tone = toneFor(person.id);
    const line = say ? clip(say, 30) : null;
    const bw = line ? Math.min(200, 18 + line.length * 5.6) : 0;
    // Bubbles over neighbouring desks sit at two heights so they do not cover each other.
    const by = Math.round(target.point.x / CELL_W) % 2 === 0 ? -50 : -76;
    // Keep the bubble on the floor near the walls.
    const bx = Math.max(
        -target.point.x + 4,
        Math.min(-bw / 2, plan.width - target.point.x - bw - 4),
    );
    return (
        <g
            ref={g}
            className={`agent${moving ? " walking" : ""}${seated ? " seated" : ""}`}
            aria-hidden="true"
        >
            <ellipse className="agent-shadow" cx={0} cy={12} rx={9} ry={3} />
            <g className="agent-legs">
                <rect className="leg leg-a" x={-5} y={6} width={4} height={8} rx={2} fill={tone} />
                <rect className="leg leg-b" x={1} y={6} width={4} height={8} rx={2} fill={tone} />
            </g>
            <g className="agent-body">
                <rect x={-8} y={-3} width={16} height={13} rx={6} fill={tone} />
                <rect x={-8} y={-3} width={16} height={13} rx={6} className="agent-sheen" />
                <circle cx={0} cy={-10} r={8.5} fill={tone} className="agent-head" />
                <text x={0} y={-7} className="agent-initials">
                    {initialsOf(person.name)}
                </text>
            </g>
            {line && !moving && (
                <g className="bubble" transform={`translate(${bx}, ${by})`}>
                    <rect width={bw} height={22} rx={11} />
                    <path
                        d={`M ${-bx - 5} 21 L ${-bx} ${-by - 21} L ${-bx + 5} 21 Z`}
                        className="bubble-tail"
                    />
                    <text x={bw / 2} y={15}>
                        {line}
                    </text>
                </g>
            )}
        </g>
    );
}

function DeskView({
    person,
    x,
    y,
    state,
    doing,
    away,
    onOpen,
}: {
    person: FloorPerson;
    x: number;
    y: number;
    state: DeskState;
    doing: string | undefined;
    away: boolean;
    onOpen: (() => void) | null;
}) {
    const label = `${person.name}, ${person.title || "employee"}. ${STATE_TEXT[state]}${
        doing ? `: ${doing}` : ""
    }${away ? ". Away from the desk" : ""}`;
    const open = onOpen
        ? {
              role: "button",
              tabIndex: 0,
              onClick: onOpen,
              onKeyDown: (e: React.KeyboardEvent) => {
                  if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onOpen();
                  }
              },
          }
        : { role: "img" };
    return (
        <g
            className={`desk desk-${state}${onOpen ? " desk-open" : ""}`}
            transform={`translate(${x}, ${y})`}
            aria-label={label}
            {...open}
        >
            <title>{label}</title>
            <rect className="desk-hit" x={2} y={2} width={CELL_W - 4} height={CELL_H - 4} rx={10} />
            <rect className="desk-top" x={15} y={10} width={80} height={32} rx={5} />
            <rect className="desk-screen" x={40} y={14} width={30} height={16} rx={3} />
            <rect className="desk-stand" x={52} y={30} width={6} height={5} />
            {state === "working" && (
                <g className="desk-typing">
                    <circle cx={48} cy={22} r={1.6} />
                    <circle cx={55} cy={22} r={1.6} />
                    <circle cx={62} cy={22} r={1.6} />
                </g>
            )}
            <circle className="desk-chair" cx={CELL_W / 2} cy={60} r={11} />
            {state === "waiting" && (
                <g className="desk-flag" transform="translate(92, 12)">
                    <circle r={8} />
                    <text y={4}>!</text>
                </g>
            )}
            <text className="desk-name" x={CELL_W / 2} y={84}>
                {clip(person.name.split(/\s+/)[0] ?? person.name, 14)}
            </text>
        </g>
    );
}

function Floor({
    plan,
    people,
    scene,
    reduced,
    onOpen,
}: {
    plan: Plan;
    people: FloorPerson[];
    scene: ReturnType<typeof deriveScene>;
    reduced: boolean;
    onOpen: ((id: string) => void) | null;
}) {
    const speech = new Map<string, string>();
    for (const t of scene.talks) {
        if (t.speaker && !speech.has(t.speaker)) speech.set(t.speaker, t.text);
        // The one who walked over opens with a line even before anyone has spoken.
        else if (!t.speaker && t.visitor && !speech.has(t.visitor)) speech.set(t.visitor, t.text);
    }
    return (
        <svg
            className="floor"
            viewBox={`0 0 ${plan.width} ${plan.height}`}
            role="group"
            aria-label="The office floor: every employee's desk, by department"
        >
            <defs>
                <pattern id="floor-tiles" width="28" height="28" patternUnits="userSpaceOnUse">
                    <rect width="28" height="28" className="tile" />
                    <path d="M 28 0 L 0 0 0 28" className="tile-line" />
                </pattern>
            </defs>
            <rect width={plan.width} height={plan.height} fill="url(#floor-tiles)" rx={18} />
            {plan.rooms.map((r) => (
                <g key={r.id} className={`room${r.meeting ? " room-meeting" : ""}`}>
                    <rect x={r.x} y={r.y} width={r.w} height={r.h} rx={12} className="room-wall" />
                    <rect
                        x={r.aisleX - 13}
                        y={r.y + r.h - 3}
                        width={26}
                        height={6}
                        className="room-door"
                    />
                    <text x={r.x + 16} y={r.y + 27} className="room-name">
                        {r.name}
                    </text>
                    {r.table && (
                        <>
                            <rect {...r.table} rx={14} className="table" />
                            {plan.seats.map((s, i) => (
                                <circle
                                    key={i}
                                    cx={s.point.x}
                                    cy={s.point.y}
                                    r={9}
                                    className="desk-chair"
                                />
                            ))}
                        </>
                    )}
                </g>
            ))}
            {people.map((p) => {
                const d = plan.desks.get(p.id);
                if (!d) return null;
                return (
                    <DeskView
                        key={p.id}
                        person={p}
                        x={d.x}
                        y={d.y}
                        state={scene.state[p.id] ?? "idle"}
                        doing={scene.doing[p.id]}
                        away={scene.places[p.id]?.kind !== "desk"}
                        onOpen={onOpen ? () => onOpen(p.id) : null}
                    />
                );
            })}
            {people.map((p) => (
                <Agent
                    key={p.id}
                    plan={plan}
                    person={p}
                    place={scene.places[p.id] ?? { kind: "desk" }}
                    say={speech.get(p.id) ?? null}
                    reduced={reduced}
                />
            ))}
        </svg>
    );
}

function Happening({
    talks,
    name,
    demo,
}: {
    talks: Talk[];
    name: (id: string | null) => string;
    demo: boolean;
}) {
    return (
        <section className="office-feed" aria-labelledby="happening">
            <h2 id="happening">Happening now</h2>
            {talks.length === 0 ? (
                <p className="office-quiet">Everyone is at their desk.</p>
            ) : (
                <ul aria-live="polite">
                    {talks.map((t) => {
                        const head =
                            t.kind === "standup"
                                ? `${t.members.length} in the meeting room`
                                : t.kind === "you"
                                  ? `${name(t.host)} is talking with you`
                                  : t.kind === "handoff"
                                    ? `${name(t.visitor)} hands work to ${name(t.host)}`
                                    : `${name(t.visitor)} went to ${name(t.host)}'s desk`;
                        const body = (
                            <>
                                <span className={`office-kind office-kind-${t.kind}`}>
                                    {TALK_TEXT[t.kind]}
                                </span>
                                <strong>{head}</strong>
                                <span className="office-said">
                                    {t.speaker ? `${name(t.speaker)}: ` : ""}
                                    {t.text}
                                </span>
                            </>
                        );
                        return (
                            <li key={t.key}>
                                {demo ? <div>{body}</div> : <Link href={t.href}>{body}</Link>}
                            </li>
                        );
                    })}
                </ul>
            )}
        </section>
    );
}

export function OfficeView({
    initial,
    demo: startInDemo = false,
}: {
    initial: OfficeOrg | null;
    /** Open on the demo company (the page was opened with ?demo). */
    demo?: boolean;
}) {
    const [org, setOrg] = useState<OfficeOrg | null>(initial);
    const [conversations, setConversations] = useState<FloorConversation[]>([]);
    const [tasks, setTasks] = useState<FloorTask[]>([]);
    const [error, setError] = useState<string | null>(null);
    const [demo, setDemo] = useState(startInDemo);
    // Starts at 0 on the server and in the browser alike (the same first render), then ticks.
    const [clock, setClock] = useState(0);
    const [open, setOpen] = useState<string | null>(null);
    const reduced = useReducedMotion();

    const loadOrg = useCallback(() => {
        api<OfficeOrg>("/org")
            .then((o) => {
                setOrg(o);
                setError(null);
            })
            .catch((e: Error) => setError(e.message));
    }, []);
    const loadActivity = useCallback(() => {
        Promise.all([
            api<{ conversations: FloorConversation[] }>("/conversations?limit=100"),
            api<{ tasks: FloorTask[] }>("/tasks?limit=200"),
        ])
            .then(([c, t]) => {
                setConversations(c.conversations);
                setTasks(t.tasks);
                setClock(Date.now());
            })
            .catch((e: Error) => setError(e.message));
    }, []);

    useEffect(() => {
        if (demo) return;
        loadOrg();
        loadActivity();
        const a = setInterval(loadActivity, POLL_MS);
        const o = setInterval(loadOrg, ORG_POLL_MS);
        return () => {
            clearInterval(a);
            clearInterval(o);
        };
    }, [demo, loadOrg, loadActivity]);
    useTaskEvents(() => {
        if (!demo) loadActivity();
    });

    // Demo: a made-up company, one new beat every few seconds.
    useEffect(() => {
        if (!demo) return;
        setClock(Date.now());
        const t = setInterval(() => setClock(Date.now()), 1_000);
        return () => clearInterval(t);
    }, [demo]);
    const demoBeat = demo ? Math.floor(clock / DEMO_BEAT_MS) : 0;
    const frame = useMemo(
        () => (demo ? demoFrame(demoBeat * DEMO_BEAT_MS) : null),
        [demo, demoBeat],
    );

    const people = useMemo(
        () => (demo ? DEMO_PEOPLE : (org?.people ?? [])).filter((p) => p.status !== "offboarded"),
        [demo, org],
    );
    const departments = demo ? DEMO_DEPARTMENTS : (org?.departments ?? []);
    const plan = useMemo(() => layoutFloor(people, departments), [people, departments]);
    const scene = useMemo(
        () =>
            deriveScene({
                people,
                conversations: frame ? frame.conversations : conversations,
                tasks: frame ? frame.tasks : tasks,
                now: frame ? demoBeat * DEMO_BEAT_MS : clock,
            }),
        [people, frame, conversations, tasks, clock, demoBeat],
    );
    const names = useMemo(() => new Map(people.map((p) => [p.id, p.name])), [people]);
    const name = (id: string | null) => (id ? (names.get(id) ?? id) : "someone");

    const counts = { working: 0, waiting: 0, idle: 0, paused: 0 };
    for (const s of Object.values(scene.state)) counts[s] += 1;

    return (
        <>
            <header className="page-head">
                <div>
                    <h1>Office</h1>
                    <p className="lede">
                        Everyone at their desk. When an employee needs a colleague, you see them
                        walk over and talk. Click a desk to open the person.
                    </p>
                </div>
                <button
                    type="button"
                    className={demo ? undefined : "quiet"}
                    onClick={() => setDemo((d) => !d)}
                    aria-pressed={demo}
                >
                    {demo ? "Back to your office" : "Watch a demo"}
                </button>
            </header>
            {!demo && <ErrorLine error={error} />}
            {demo && (
                <p className="office-banner">Demo: a made-up company. Nothing here is your data.</p>
            )}
            {people.length === 0 ? (
                <div className="empty">
                    <p>
                        {org === null
                            ? error
                                ? "The office could not be loaded. Is the local stack running (just up-all)? Meanwhile, watch the demo."
                                : "Opening the office..."
                            : "Nobody works here yet. Hire your first employee on the Organisation page."}
                    </p>
                    <p>
                        <Link href="/org">Go to Organisation</Link>
                    </p>
                </div>
            ) : (
                <div className="office">
                    <div className="office-floor">
                        <Floor
                            plan={plan}
                            people={people}
                            scene={scene}
                            reduced={reduced}
                            onOpen={demo ? null : setOpen}
                        />
                        <ul className="office-legend" aria-label="Desk lights">
                            {(Object.keys(STATE_TEXT) as DeskState[]).map((s) => (
                                <li key={s}>
                                    <span className={`office-dot office-dot-${s}`} />
                                    {STATE_TEXT[s]}{" "}
                                    <span className="office-count">{counts[s]}</span>
                                </li>
                            ))}
                        </ul>
                    </div>
                    <Happening talks={scene.talks} name={name} demo={demo} />
                </div>
            )}
            {open && !demo && (
                <EmployeePopup
                    id={open}
                    onClose={() => setOpen(null)}
                    onOpen={setOpen}
                    onChanged={loadOrg}
                />
            )}
        </>
    );
}
