"use client";
// Weekly reports: every employee's week, reported to you, the CEO. The facts come from the
// platform; each employee's case is its own claim (claims citing no task of the week are struck);
// its lead recommends; you decide. "Let go" pauses the employee, so it can be undone.

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, when } from "./api";
import { Avatar, ErrorLine } from "./bits";

type Verdict = "keep" | "watch" | "let_go";

interface Item {
    task_id: string;
    title: string;
    status: string;
    output: string;
}

export interface Review {
    id: string;
    week_start: string | null;
    week_end: string | null;
    status: "collecting" | "recommending" | "summarising" | "done" | "failed";
    started_by: string;
    people: number;
    standing: {
        payroll_usd: string;
        model_cost_usd: string;
        people: number;
        unpaid: number;
        idle: number;
        recommended: Record<string, number>;
        where_we_stand: string;
        strong: string[];
        concerns: string[];
        by: string | null;
    } | null;
    error: string | null;
    created_at: string | null;
}

interface Report {
    employee_id: string;
    name: string;
    title: string;
    is_co_ceo: boolean;
    model: string;
    weekly_salary_usd: string | null;
    facts: {
        finished: Item[];
        failed: Item[];
        open: Item[];
        runs: number;
        tokens: number;
        model_cost_usd: string;
        run_hours: number;
        capped: boolean;
        idle: boolean;
    };
    case: {
        summary: string;
        highlights: { task_id: string; worth: string }[];
        justified: string;
        why: string;
        struck: number;
        fallback: boolean;
    };
    recommendation: {
        by: string | null;
        verdict: Verdict | null;
        reason: string;
        automatic: boolean;
    };
    verdict: Verdict | null;
    verdict_note: string;
    decided_by: string | null;
    decided_at: string | null;
}

const VERDICT_TEXT: Record<Verdict, string> = { keep: "Keep", watch: "Watch", let_go: "Let go" };
const STAGE_TEXT: Record<Review["status"], string> = {
    collecting: "Everyone is writing up their week",
    recommending: "Leads are reading the reports",
    summarising: "Your co-CEO is summing up",
    done: "Ready for you",
    failed: "Could not finish",
};

const money = (v: string | null | undefined, digits = 0) =>
    v == null || v === ""
        ? "not set"
        : `$${Number(v).toLocaleString(undefined, {
              minimumFractionDigits: digits,
              maximumFractionDigits: digits,
          })}`;

const day = (iso: string) =>
    new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });

const week = (r: Review) =>
    r.week_start && r.week_end ? `${day(r.week_start)} to ${day(r.week_end)}` : "This week";

/** The week, plus the time it was asked for when two reviews cover the same days. */
const pill = (r: Review, all: Review[]) => {
    const twin = all.some((o) => o.id !== r.id && week(o) === week(r));
    if (!twin || !r.created_at) return week(r);
    const at = new Date(r.created_at).toLocaleTimeString(undefined, {
        hour: "numeric",
        minute: "2-digit",
    });
    return `${week(r)}, asked ${at}`;
};

function VerdictChip({ v, label }: { v: Verdict | null; label?: string }) {
    if (!v) return null;
    return (
        <span className={`verdict verdict-${v}`}>
            {label ? `${label}: ` : ""}
            {VERDICT_TEXT[v]}
        </span>
    );
}

function Standing({ review, names }: { review: Review; names: Map<string, string> }) {
    const s = review.standing;
    if (!s) return null;
    const rec = s.recommended;
    const name = (id: string) => names.get(id) ?? id;
    return (
        <section className="standing" aria-labelledby="standing">
            <h2 id="standing">Where we stand</h2>
            <div className="stats">
                <div className="stat">
                    <span className="label">Payroll this week</span>
                    <span className="big">{money(s.payroll_usd)}</span>
                    {s.unpaid > 0 && <span className="meta">{s.unpaid} without a salary</span>}
                </div>
                <div className="stat">
                    <span className="label">Model cost</span>
                    <span className="big">{money(s.model_cost_usd, 2)}</span>
                    <span className="meta">what their runs actually cost</span>
                </div>
                <div className="stat">
                    <span className="label">People</span>
                    <span className="big">{s.people}</span>
                    {s.idle > 0 && <span className="meta">{s.idle} with no work recorded</span>}
                </div>
                <div className="stat">
                    <span className="label">Leads recommend</span>
                    <span className="recs">
                        <span className="verdict verdict-keep">{rec.keep ?? 0} keep</span>
                        <span className="verdict verdict-watch">{rec.watch ?? 0} watch</span>
                        <span className="verdict verdict-let_go">{rec.let_go ?? 0} let go</span>
                    </span>
                </div>
            </div>
            {s.where_we_stand && (
                <blockquote className="ceo-note">
                    <p className="prose">{s.where_we_stand}</p>
                    <footer className="meta">
                        {s.by ? `${name(s.by)}, your co-CEO` : "Computed from the reports"}
                    </footer>
                </blockquote>
            )}
            {(s.strong.length > 0 || s.concerns.length > 0) && (
                <p className="people-notes">
                    {s.strong.length > 0 && (
                        <span>
                            Earning it: <strong>{s.strong.map(name).join(", ")}</strong>
                        </span>
                    )}
                    {s.concerns.length > 0 && (
                        <span>
                            Worth a look: <strong>{s.concerns.map(name).join(", ")}</strong>
                        </span>
                    )}
                </p>
            )}
        </section>
    );
}

function Work({ name, items }: { name: string; items: Item[] }) {
    if (!items.length) return null;
    return (
        <div className="work">
            <h4>
                {name} ({items.length})
            </h4>
            <ul>
                {items.map((t) => (
                    <li key={t.task_id}>
                        <Link href={`/tasks/${t.task_id}`}>{t.title}</Link>
                        {t.output && <p className="meta clamp">{t.output}</p>}
                    </li>
                ))}
            </ul>
        </div>
    );
}

function ReportCard({
    review,
    r,
    lead,
    onDecided,
}: {
    review: Review;
    r: Report;
    lead: string | null;
    onDecided: () => void;
}) {
    const [open, setOpen] = useState(false);
    const [note, setNote] = useState(r.verdict_note);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const f = r.facts;
    const titles = new Map(
        [...f.finished, ...f.failed, ...f.open].map((t) => [t.task_id, t.title]),
    );

    async function decide(verdict: Verdict) {
        if (
            verdict === "let_go" &&
            !window.confirm(`Let ${r.name} go? This pauses them. You can resume them later.`)
        ) {
            return;
        }
        setBusy(true);
        setError(null);
        try {
            await api(`/reviews/${review.id}/reports/${r.employee_id}/decide`, {
                method: "POST",
                body: { verdict, note: note.trim() },
            });
            onDecided();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    return (
        <li className={`report${r.verdict ? ` report-${r.verdict}` : ""}`}>
            <button
                type="button"
                className="report-head"
                aria-expanded={open}
                onClick={() => setOpen(!open)}
            >
                <Avatar id={r.employee_id} name={r.name} />
                <span className="report-who">
                    <span className="task-title">{r.name}</span>
                    <span className="meta">
                        {r.title || (r.is_co_ceo ? "Co-CEO" : r.employee_id)}, {r.model}
                    </span>
                </span>
                <span className="report-numbers">
                    <span>
                        <span className="label">Salary</span>
                        {money(r.weekly_salary_usd)}
                        {r.weekly_salary_usd ? "/wk" : ""}
                    </span>
                    <span>
                        <span className="label">Done</span>
                        {f.finished.length}
                        {f.capped ? "+" : ""}
                        {f.failed.length > 0 && (
                            <span className="bad"> / {f.failed.length} failed</span>
                        )}
                    </span>
                    <span>
                        <span className="label">Model cost</span>
                        {money(f.model_cost_usd, 2)}
                    </span>
                </span>
                <span className="report-verdicts">
                    {r.recommendation.verdict && r.recommendation.by && (
                        <VerdictChip
                            v={r.recommendation.verdict}
                            label={lead ?? r.recommendation.by}
                        />
                    )}
                    {r.verdict ? (
                        <span className={`decided decided-${r.verdict}`}>
                            You: {VERDICT_TEXT[r.verdict]}
                        </span>
                    ) : (
                        <span className="undecided">To decide</span>
                    )}
                </span>
            </button>
            {open && (
                <div className="report-body">
                    <div className="report-cols">
                        <section>
                            <h3>What the platform recorded</h3>
                            {f.idle ? (
                                <p className="meta">No tasks and no runs this week.</p>
                            ) : (
                                <>
                                    <Work name="Finished" items={f.finished} />
                                    <Work name="Failed or cancelled" items={f.failed} />
                                    <Work name="Still open" items={f.open} />
                                    <p className="meta">
                                        {f.runs} runs, {f.tokens.toLocaleString()} tokens,{" "}
                                        {f.run_hours} hours on runs.
                                    </p>
                                </>
                            )}
                        </section>
                        <section>
                            <h3>Their case</h3>
                            <p className="claim-note meta">
                                Their own words: a claim, not evidence.
                            </p>
                            <p className="prose">{r.case.summary}</p>
                            {r.case.highlights.length > 0 && (
                                <ul className="highlights">
                                    {r.case.highlights.map((h) => (
                                        <li key={h.task_id + h.worth}>
                                            <Link href={`/tasks/${h.task_id}`}>
                                                {titles.get(h.task_id) ?? h.task_id}
                                            </Link>
                                            : {h.worth}
                                        </li>
                                    ))}
                                </ul>
                            )}
                            <p>
                                Justified, in their view: <strong>{r.case.justified}</strong>
                                {r.case.why ? `. ${r.case.why}` : ""}
                            </p>
                            {r.case.struck > 0 && (
                                <p className="struck">
                                    {r.case.struck} claim{r.case.struck === 1 ? "" : "s"} struck:
                                    they cited no task from this week.
                                </p>
                            )}
                            {r.case.fallback && (
                                <p className="meta">
                                    Not in the format asked for: shown as written.
                                </p>
                            )}
                            {r.recommendation.reason && (
                                <>
                                    <h3>
                                        {r.recommendation.by
                                            ? `${lead ?? r.recommendation.by} recommends`
                                            : "Recommendation"}
                                    </h3>
                                    <p>
                                        {r.recommendation.verdict && r.recommendation.by && (
                                            <VerdictChip v={r.recommendation.verdict} />
                                        )}{" "}
                                        {r.recommendation.reason}
                                    </p>
                                </>
                            )}
                        </section>
                    </div>
                    {review.status === "done" && (
                        <div className="decide">
                            <label>
                                <span>Your note (optional)</span>
                                <input
                                    value={note}
                                    onChange={(e) => setNote(e.target.value)}
                                    maxLength={2000}
                                    placeholder="Why you decided this"
                                />
                            </label>
                            <div className="row-actions">
                                {(["keep", "watch", "let_go"] as Verdict[]).map((v) => (
                                    <button
                                        key={v}
                                        type="button"
                                        className={`verdict-btn verdict-btn-${v}`}
                                        aria-pressed={r.verdict === v}
                                        disabled={busy}
                                        onClick={() => decide(v)}
                                    >
                                        {VERDICT_TEXT[v]}
                                    </button>
                                ))}
                                {r.decided_at && (
                                    <span className="meta">
                                        Decided by {r.decided_by} {when(r.decided_at)}
                                    </span>
                                )}
                            </div>
                            <ErrorLine error={error} />
                        </div>
                    )}
                </div>
            )}
        </li>
    );
}

type Filter = "all" | "undecided" | "flagged";

export function ReviewsView({ initial }: { initial: Review[] | null }) {
    const [reviews, setReviews] = useState<Review[] | null>(initial);
    const [selected, setSelected] = useState<string | null>(initial?.[0]?.id ?? null);
    const [detail, setDetail] = useState<{ review: Review; reports: Report[] } | null>(null);
    const [filter, setFilter] = useState<Filter>("all");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const loadList = useCallback(() => {
        api<{ reviews: Review[] }>("/reviews")
            .then((r) => {
                setReviews(r.reviews);
                setSelected((s) => s ?? r.reviews[0]?.id ?? null);
            })
            .catch((e: Error) => setError(e.message));
    }, []);
    useEffect(loadList, [loadList]);

    const loadDetail = useCallback(() => {
        if (!selected) return;
        api<{ review: Review; reports: Report[] }>(`/reviews/${selected}`)
            .then(setDetail)
            .catch((e: Error) => setError(e.message));
    }, [selected]);
    useEffect(loadDetail, [loadDetail]);

    // While a review is being written, check on it every few seconds.
    const running = detail && !["done", "failed"].includes(detail.review.status);
    useEffect(() => {
        if (!running) return;
        const t = setInterval(() => {
            loadDetail();
            loadList();
        }, 3000);
        return () => clearInterval(t);
    }, [running, loadDetail, loadList]);

    async function start() {
        setBusy(true);
        setError(null);
        try {
            const r = await api<Review>("/reviews", { method: "POST", body: {} });
            setSelected(r.id);
            loadList();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    const names = useMemo(
        () => new Map((detail?.reports ?? []).map((r) => [r.employee_id, r.name])),
        [detail],
    );
    const shown = (detail?.reports ?? []).filter((r) =>
        filter === "undecided"
            ? !r.verdict
            : filter === "flagged"
              ? r.recommendation.verdict === "let_go" || r.facts.idle
              : true,
    );
    const undecided = (detail?.reports ?? []).filter((r) => !r.verdict).length;

    return (
        <>
            <header className="page-head">
                <div>
                    <h1>Weekly reports</h1>
                    <p className="lede">
                        Every employee reports on its week. The facts come from what the platform
                        recorded; their case is their own; their lead recommends. You decide whether
                        the work justified the salary.
                    </p>
                </div>
                <button type="button" onClick={start} disabled={busy || !!running}>
                    Ask for this week&apos;s reports
                </button>
            </header>
            <ErrorLine error={error} />
            {reviews && reviews.length === 0 && (
                <div className="rows empty">
                    No weekly reports yet. Ask for this week&apos;s: every active employee writes up
                    the last 7 days.
                </div>
            )}
            {reviews && reviews.length > 1 && (
                <nav className="weeks" aria-label="Weeks">
                    {reviews.map((r) => (
                        <button
                            key={r.id}
                            type="button"
                            className="week-pill"
                            suppressHydrationWarning // dates read in the viewer's time zone
                            aria-pressed={r.id === selected}
                            onClick={() => {
                                setDetail(null);
                                setSelected(r.id);
                            }}
                        >
                            {pill(r, reviews)}
                            {r.status !== "done" && <span className="meta"> ({r.status})</span>}
                        </button>
                    ))}
                </nav>
            )}
            {detail && (
                <>
                    {detail.review.status !== "done" && (
                        <div className={`progress progress-${detail.review.status}`} role="status">
                            <strong>{STAGE_TEXT[detail.review.status]}</strong>
                            <span className="meta">
                                {detail.reports.length} of {detail.review.people || "?"} reports in
                            </span>
                            {detail.review.error && <p className="error">{detail.review.error}</p>}
                        </div>
                    )}
                    <Standing review={detail.review} names={names} />
                    <section className="section" aria-labelledby="reports">
                        <div className="reports-head">
                            <h2 id="reports">
                                {week(detail.review)}
                                {detail.review.status === "done" && undecided > 0 && (
                                    <span className="meta"> {undecided} to decide</span>
                                )}
                            </h2>
                            <div className="filter-tabs" role="group" aria-label="Show">
                                {(
                                    [
                                        ["all", "Everyone"],
                                        ["undecided", "To decide"],
                                        ["flagged", "Flagged"],
                                    ] as [Filter, string][]
                                ).map(([k, label]) => (
                                    <button
                                        key={k}
                                        type="button"
                                        className="filter-tab"
                                        aria-pressed={filter === k}
                                        onClick={() => setFilter(k)}
                                    >
                                        {label}
                                    </button>
                                ))}
                            </div>
                        </div>
                        {shown.length === 0 ? (
                            <div className="rows empty">Nobody here.</div>
                        ) : (
                            <ul className="review-list">
                                {shown.map((r) => (
                                    <ReportCard
                                        key={r.employee_id}
                                        review={detail.review}
                                        r={r}
                                        lead={
                                            r.recommendation.by
                                                ? (names.get(r.recommendation.by) ?? null)
                                                : null
                                        }
                                        onDecided={loadDetail}
                                    />
                                ))}
                            </ul>
                        )}
                    </section>
                </>
            )}
        </>
    );
}
