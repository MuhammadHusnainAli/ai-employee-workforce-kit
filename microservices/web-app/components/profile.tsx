"use client";
// The employee pop-up: everything about one person at a glance. Who they are and where they sit,
// what they cost, what they are doing right now, their local time, their week and their last
// review; and what you can do: give a task, set their time zone, offboard, delete.

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, when } from "./api";
import { Avatar, ErrorLine } from "./bits";

interface Brief {
    id: string;
    name: string;
    title: string;
}

export interface Profile {
    employee: {
        id: string;
        name: string;
        title: string;
        status: "active" | "paused" | "offboarded";
        is_co_ceo: boolean;
        department: string | null;
        model: string | null;
        weekly_salary_usd: string | null;
        salary_usd: string | null;
        salary_period: string | null;
        time_zone: string;
        offboard_reason: string | null;
    };
    version: {
        version: number;
        role: string;
        instructions: string;
        model: string;
        tools: string[];
    } | null;
    manager: Brief | null;
    co_ceo: Brief | null;
    reports: Brief[];
    now: {
        task_id: string;
        title: string;
        status: string;
        since: string | null;
        steps: number;
        cost_usd: string;
    }[];
    week: {
        finished: number;
        failed: number;
        open: number;
        runs: number;
        model_cost_usd: string;
        hours: number;
    };
    recent: { task_id: string; title: string; status: string; at: string | null }[];
    last_review: {
        review_id: string;
        recommendation: string | null;
        recommended_by: string | null;
        verdict: string | null;
        justified: string | null;
    } | null;
    model_requests: {
        id: string;
        from_model: string;
        to_model: string;
        status: string;
        approver_id: string | null;
    }[];
}

const STATUS_TEXT: Record<string, string> = {
    running: "Working on",
    waiting_human: "Waiting for you on",
    queued: "Next up",
};
const VERDICT: Record<string, string> = { keep: "Keep", watch: "Watch", let_go: "Let go" };

function zones(): string[] {
    try {
        const intl = Intl as unknown as { supportedValuesOf?: (k: string) => string[] };
        return intl.supportedValuesOf?.("timeZone") ?? ["UTC"];
    } catch {
        return ["UTC"];
    }
}

/** Their local time, ticking while the pop-up is open. */
function LocalTime({ zone }: { zone: string }) {
    const [now, setNow] = useState(() => new Date());
    useEffect(() => {
        const t = setInterval(() => setNow(new Date()), 15_000);
        return () => clearInterval(t);
    }, []);
    let text: string;
    try {
        text = now.toLocaleTimeString(undefined, {
            timeZone: zone,
            hour: "numeric",
            minute: "2-digit",
            weekday: "short",
        });
    } catch {
        text = "unknown";
    }
    return (
        <span>
            <strong>{text}</strong> <span className="meta">{zone}</span>
        </span>
    );
}

export function EmployeePopup({
    id,
    onClose,
    onOpen,
    onChanged,
}: {
    id: string;
    onClose: () => void;
    /** Switch the pop-up to someone else (their manager, a report). */
    onOpen: (id: string) => void;
    /** Something changed (offboarded, deleted, time zone): refresh the page behind. */
    onChanged: () => void;
}) {
    const [p, setP] = useState<Profile | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    const [editingZone, setEditingZone] = useState(false);
    const close = useRef<HTMLButtonElement>(null);

    const load = useCallback(() => {
        api<Profile>(`/employees/${id}/profile`)
            .then((x) => {
                setP(x);
                setError(null);
            })
            .catch((e: Error) => setError(e.message));
    }, [id]);

    // Live while open: what they are doing changes under you.
    useEffect(() => {
        setP(null);
        load();
        const t = setInterval(load, 5000);
        return () => clearInterval(t);
    }, [load]);

    useEffect(() => {
        close.current?.focus();
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [onClose]);

    async function act(fn: () => Promise<unknown>) {
        setBusy(true);
        setError(null);
        try {
            await fn();
            onChanged();
            load();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    function offboard() {
        if (!p) return;
        const reason = window.prompt(
            `Offboard ${p.employee.name}? They stop working now, their open tasks are cancelled, ` +
                "their reports move to their manager, and their team and leads are told.\n\n" +
                "Reason (optional, shared with the team):",
            "",
        );
        if (reason === null) return;
        void act(() =>
            api(`/employees/${id}/offboard`, { method: "POST", body: { reason: reason.trim() } }),
        );
    }

    function remove() {
        if (!p) return;
        if (
            !window.confirm(
                `Delete ${p.employee.name} for good? Their past tasks and reports keep their name. ` +
                    "This cannot be undone.",
            )
        ) {
            return;
        }
        setBusy(true);
        api(`/employees/${id}`, { method: "DELETE" })
            .then(() => {
                onChanged();
                onClose();
            })
            .catch((e: Error) => {
                setError(e.message);
                setBusy(false);
            });
    }

    const e = p?.employee;
    const gone = e?.status === "offboarded";
    return (
        <div
            className="popup-backdrop"
            onMouseDown={(ev) => ev.target === ev.currentTarget && onClose()}
        >
            <div className="popup" role="dialog" aria-modal="true" aria-labelledby="popup-name">
                <button
                    type="button"
                    ref={close}
                    className="popup-close"
                    aria-label="Close"
                    onClick={onClose}
                >
                    ×
                </button>
                <ErrorLine error={error} />
                {!p ? (
                    !error && <p className="meta">Loading.</p>
                ) : (
                    <>
                        <header className="popup-head">
                            <Avatar id={e!.id} name={e!.name} size="lg" />
                            <div>
                                <h2 id="popup-name">{e!.name}</h2>
                                <p className="meta">
                                    {[e!.title || (e!.is_co_ceo ? "Co-CEO" : ""), e!.department]
                                        .filter(Boolean)
                                        .join(", ") || e!.id}
                                </p>
                            </div>
                            <span
                                className={
                                    gone
                                        ? "chip chip-gone"
                                        : e!.status === "paused"
                                          ? "chip chip-held"
                                          : "chip chip-on"
                                }
                            >
                                {gone
                                    ? "Offboarded"
                                    : e!.status === "paused"
                                      ? "Paused"
                                      : "Working"}
                            </span>
                        </header>
                        {gone && e!.offboard_reason && (
                            <p className="meta">Left the company: {e!.offboard_reason}</p>
                        )}

                        <div className="popup-facts">
                            <div>
                                <span className="label">Local time</span>
                                {editingZone ? (
                                    <select
                                        defaultValue={e!.time_zone}
                                        autoFocus
                                        onChange={(ev) => {
                                            setEditingZone(false);
                                            void act(() =>
                                                api(`/org/people/${id}/time-zone`, {
                                                    method: "POST",
                                                    body: { time_zone: ev.target.value },
                                                }),
                                            );
                                        }}
                                        onBlur={() => setEditingZone(false)}
                                    >
                                        {zones().map((z) => (
                                            <option key={z}>{z}</option>
                                        ))}
                                    </select>
                                ) : (
                                    <button
                                        type="button"
                                        className="link-btn"
                                        title="Change time zone"
                                        onClick={() => setEditingZone(true)}
                                        disabled={gone}
                                    >
                                        <LocalTime zone={e!.time_zone} />
                                    </button>
                                )}
                            </div>
                            <div>
                                <span className="label">Model</span>
                                <strong>{p.version?.model ?? e!.model ?? "None yet"}</strong>
                            </div>
                            <div>
                                <span className="label">Salary</span>
                                <strong>
                                    {e!.weekly_salary_usd
                                        ? `$${Number(e!.weekly_salary_usd).toLocaleString()}/wk`
                                        : "Not set"}
                                </strong>
                            </div>
                            <div>
                                <span className="label">Reports to</span>
                                {p.manager ? (
                                    <button
                                        type="button"
                                        className="link-btn"
                                        onClick={() => onOpen(p.manager!.id)}
                                    >
                                        {p.manager.name}
                                    </button>
                                ) : (
                                    <strong>You</strong>
                                )}
                            </div>
                        </div>

                        <section className="popup-now" aria-label="Right now">
                            <h3>Right now</h3>
                            {p.now.length === 0 ? (
                                <p className="meta">
                                    {gone ? "Gone." : "Nothing open: free for work."}
                                </p>
                            ) : (
                                <ul>
                                    {p.now.map((n) => (
                                        <li key={n.task_id} data-status={n.status}>
                                            <span className="now-dot" aria-hidden="true" />
                                            {STATUS_TEXT[n.status] ?? n.status}{" "}
                                            <Link href={`/tasks/${n.task_id}`}>{n.title}</Link>
                                            <span className="meta">
                                                {" "}
                                                {n.steps ? `step ${n.steps}, ` : ""}since{" "}
                                                {when(n.since)}
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </section>

                        <section aria-label="This week">
                            <h3>This week</h3>
                            <div className="week-stats">
                                <span>
                                    <strong>{p.week.finished}</strong> done
                                </span>
                                <span className={p.week.failed ? "bad" : ""}>
                                    <strong>{p.week.failed}</strong> failed
                                </span>
                                <span>
                                    <strong>{p.week.open}</strong> open
                                </span>
                                <span>
                                    <strong>${Number(p.week.model_cost_usd).toFixed(2)}</strong>{" "}
                                    model cost
                                </span>
                                <span>
                                    <strong>{p.week.hours}</strong> h on runs
                                </span>
                            </div>
                            {p.last_review && (
                                <p className="meta">
                                    Last weekly review:{" "}
                                    {p.last_review.recommended_by
                                        ? `${p.last_review.recommended_by} recommended ${VERDICT[p.last_review.recommendation ?? ""] ?? "nothing"}`
                                        : "reports to you directly, no recommendation"}
                                    {p.last_review.verdict
                                        ? `, you decided ${VERDICT[p.last_review.verdict]}`
                                        : ", not decided yet"}
                                    . <Link href="/reviews">Open reports</Link>
                                </p>
                            )}
                        </section>

                        {p.version && (
                            <section aria-label="Role">
                                <h3>Role</h3>
                                <p>{p.version.role}</p>
                                <p className="meta">
                                    Version {p.version.version}. Tools:{" "}
                                    {p.version.tools.join(", ") || "none"}.
                                </p>
                            </section>
                        )}

                        {p.reports.length > 0 && (
                            <section aria-label="Team">
                                <h3>Team ({p.reports.length})</h3>
                                <div className="team-chips">
                                    {p.reports.map((r) => (
                                        <button
                                            key={r.id}
                                            type="button"
                                            className="team-chip"
                                            onClick={() => onOpen(r.id)}
                                        >
                                            <Avatar id={r.id} name={r.name} size="sm" />
                                            {r.name}
                                        </button>
                                    ))}
                                </div>
                            </section>
                        )}

                        {p.recent.length > 0 && (
                            <section aria-label="Recent work">
                                <h3>Recent work</h3>
                                <ul className="recent">
                                    {p.recent.map((r) => (
                                        <li key={r.task_id}>
                                            <Link href={`/tasks/${r.task_id}`}>{r.title}</Link>{" "}
                                            <span className={`meta status-word-${r.status}`}>
                                                {r.status.replace("_", " ")} {when(r.at)}
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            </section>
                        )}

                        {p.model_requests.some((m) => m.status === "pending") && (
                            <p className="meta">
                                Asked for{" "}
                                {p.model_requests.find((m) => m.status === "pending")!.to_model},
                                waiting for{" "}
                                {p.model_requests.find((m) => m.status === "pending")!
                                    .approver_id ?? "you"}
                                .
                            </p>
                        )}

                        <footer className="popup-actions">
                            {!gone && (
                                <Link className="btn" href={`/tasks?employee=${id}`}>
                                    Give a task
                                </Link>
                            )}
                            <Link className="btn quiet" href={`/employees?employee=${id}`}>
                                Full page
                            </Link>
                            <span className="push" />
                            {gone ? (
                                <button
                                    type="button"
                                    className="danger"
                                    disabled={busy}
                                    onClick={remove}
                                >
                                    Delete
                                </button>
                            ) : (
                                <button
                                    type="button"
                                    className="danger"
                                    disabled={busy}
                                    onClick={offboard}
                                >
                                    Offboard
                                </button>
                            )}
                        </footer>
                    </>
                )}
            </div>
        </div>
    );
}
