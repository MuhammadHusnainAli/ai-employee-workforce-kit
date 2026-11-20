"use client";
// Employees: create one, see who it is and what it may do, change it (a new version), pause it.

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, when } from "./api";
import { Avatar, ErrorLine } from "./bits";
import { useModelNames } from "./models";
import { type Org, weekly } from "./org";

export interface Employee {
    id: string;
    name: string;
    status: "active" | "paused" | "offboarded";
    active_version: number;
    created_at: string | null;
}

interface Version {
    version: number;
    role: string;
    instructions: string;
    model: string;
    tools: { tool: string; tier: string }[];
    max_steps: number | null;
    max_cost_usd: string | null;
    created_by: string;
    created_at: string | null;
}

interface Detail {
    employee: Employee;
    active_version: Version | null;
}

/** What agent-runtime can run today; tools that reach outside arrive with integrations. */
const TOOLS = [
    { name: "word_count", what: "Count the words in a text" },
    { name: "char_count", what: "Count the characters in a text" },
    { name: "current_time", what: "Tell the current date and time" },
];
const MODEL_LABEL: Record<string, string> = {
    "local-mock": "Local test model (no key needed)",
    "claude-haiku": "Claude Haiku",
    "claude-sonnet": "Claude Sonnet",
};

const slug = (name: string) =>
    name
        .toLowerCase()
        .normalize("NFKD")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .replace(/^([^a-z])/, "e-$1")
        .slice(0, 63);

interface Draft {
    name: string;
    id: string;
    role: string;
    instructions: string;
    model: string;
    tools: string[];
    max_steps: number;
    max_cost_usd: string;
}

const EMPTY: Draft = {
    name: "",
    id: "",
    role: "",
    instructions: "",
    model: "local-mock",
    tools: ["word_count"],
    max_steps: 10,
    max_cost_usd: "0.50",
};

function EmployeeForm({
    start,
    editing,
    onDone,
    onCancel,
}: {
    start: Draft;
    editing: boolean;
    onDone: (id: string) => void;
    onCancel: () => void;
}) {
    const [d, setD] = useState<Draft>(start);
    const models = useModelNames();
    const [idTouched, setIdTouched] = useState(editing);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);
    // One key per draft: a double click or a retry publishes once.
    const [key] = useState(() => crypto.randomUUID());
    const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }));

    async function submit(e: React.FormEvent) {
        e.preventDefault();
        setBusy(true);
        setError(null);
        const version = {
            role: d.role.trim(),
            instructions: d.instructions.trim(),
            model: d.model,
            tools: d.tools.map((tool) => ({ tool, tier: "R0" })),
            max_steps: d.max_steps,
            max_cost_usd: d.max_cost_usd.trim(),
        };
        try {
            if (editing) {
                await api(`/employees/${d.id}/versions`, { method: "POST", key, body: version });
            } else {
                await api("/employees", {
                    method: "POST",
                    key,
                    body: { id: d.id, name: d.name.trim(), ...version },
                });
            }
            onDone(d.id);
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    return (
        <form className="employee-form" onSubmit={submit}>
            <h2>{editing ? `Change ${d.name}` : "New employee"}</h2>
            {!editing && (
                <div className="two">
                    <label>
                        <span>Name</span>
                        <input
                            value={d.name}
                            onChange={(e) => {
                                set("name", e.target.value);
                                if (!idTouched) set("id", slug(e.target.value));
                            }}
                            placeholder="Ana from Support"
                            required
                        />
                    </label>
                    <label>
                        <span>ID (used in tasks and the API)</span>
                        <input
                            value={d.id}
                            onChange={(e) => {
                                setIdTouched(true);
                                set("id", e.target.value);
                            }}
                            pattern="[a-z][a-z0-9-]{1,62}"
                            title="Lower-case letters, digits and '-', starting with a letter"
                            required
                        />
                    </label>
                </div>
            )}
            <label>
                <span>Role: what is this employee for?</span>
                <input
                    value={d.role}
                    onChange={(e) => set("role", e.target.value)}
                    placeholder="Answers billing questions from Acme's customers."
                    required
                />
            </label>
            <label>
                <span>Instructions: how should it work?</span>
                <textarea
                    value={d.instructions}
                    onChange={(e) => set("instructions", e.target.value)}
                    rows={5}
                    placeholder="Be brief and friendly. Check the order before answering. Never promise refunds outside the 30-day policy."
                />
            </label>
            <div className="two">
                <label>
                    <span>Model</span>
                    <select value={d.model} onChange={(e) => set("model", e.target.value)}>
                        {models.map((m) => (
                            <option key={m} value={m}>
                                {MODEL_LABEL[m] ?? m}
                            </option>
                        ))}
                    </select>
                </label>
                <div className="two">
                    <label>
                        <span>Most steps per task</span>
                        <input
                            type="number"
                            min={1}
                            max={100}
                            value={d.max_steps}
                            onChange={(e) => set("max_steps", Number(e.target.value))}
                        />
                    </label>
                    <label>
                        <span>Most spend per task ($)</span>
                        <input
                            value={d.max_cost_usd}
                            onChange={(e) => set("max_cost_usd", e.target.value)}
                            inputMode="decimal"
                        />
                    </label>
                </div>
            </div>
            <fieldset className="tools">
                <legend>Tools it may use</legend>
                {TOOLS.map((t) => (
                    <label key={t.name} className="check">
                        <input
                            type="checkbox"
                            checked={d.tools.includes(t.name)}
                            onChange={(e) =>
                                set(
                                    "tools",
                                    e.target.checked
                                        ? [...d.tools, t.name]
                                        : d.tools.filter((x) => x !== t.name),
                                )
                            }
                        />
                        {t.what}
                    </label>
                ))}
                <p className="meta">
                    Email, calendars and other systems arrive with integrations. Tools that change
                    things outside will ask for your approval.
                </p>
            </fieldset>
            <ErrorLine error={error} />
            <div className="row-actions">
                <button type="submit" disabled={busy}>
                    {editing ? "Publish the change" : "Create employee"}
                </button>
                <button type="button" className="quiet" onClick={onCancel}>
                    Cancel
                </button>
            </div>
            {editing && (
                <p className="meta">Tasks already running keep the version they started with.</p>
            )}
        </form>
    );
}

/** Where someone sits in the organisation, when the org service knows them. */
interface Place {
    title: string;
    department: string | null;
    manager: string | null;
    is_co_ceo: boolean;
    model: string | null;
    salary_usd: string | null;
    salary_period: "hour" | "year" | null;
    weekly_salary_usd: string | null;
}

interface ModelRequest {
    id: string;
    employee_id: string;
    from_model: string;
    to_model: string;
    reason: string;
    approver_id: string | null;
    status: "pending" | "approved" | "rejected";
    decided_by: string | null;
    decision_note: string;
    new_version: number | null;
    created_at: string | null;
}

/** What the person pays: an amount per hour or per year. The week is what the work must clear. */
function SalaryEditor({
    employeeId,
    place,
    onDone,
}: {
    employeeId: string;
    place: Place;
    onDone: () => void;
}) {
    const [open, setOpen] = useState(false);
    const [amount, setAmount] = useState(place.salary_usd ?? "");
    const [period, setPeriod] = useState<"hour" | "year">(place.salary_period ?? "year");
    const [error, setError] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);

    async function save(e: React.FormEvent) {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
            await api(`/org/people/${employeeId}/salary`, {
                method: "POST",
                body: { salary_usd: amount.trim(), salary_period: period },
            });
            setOpen(false);
            onDone();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    if (!open) {
        return (
            <button type="button" className="quiet small" onClick={() => setOpen(true)}>
                {place.weekly_salary_usd ? "Change salary" : "Set salary"}
            </button>
        );
    }
    return (
        <form className="salary-form" onSubmit={save}>
            <label>
                <span>Salary ($)</span>
                <input
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    inputMode="decimal"
                    placeholder="Empty clears it"
                    autoFocus
                />
            </label>
            <label>
                <span>Per</span>
                <select
                    value={period}
                    onChange={(e) => setPeriod(e.target.value as "hour" | "year")}
                >
                    <option value="year">Year</option>
                    <option value="hour">Hour</option>
                </select>
            </label>
            <button type="submit" disabled={busy}>
                Save
            </button>
            <button type="button" className="quiet" onClick={() => setOpen(false)}>
                Cancel
            </button>
            <ErrorLine error={error} />
        </form>
    );
}

/** This employee's requests for another model. The department head decides; the person can
 * overrule. Approving publishes a new version; running tasks keep the old model. */
function ModelRequests({ employeeId, onChange }: { employeeId: string; onChange: () => void }) {
    const [requests, setRequests] = useState<ModelRequest[] | null>(null);
    const [error, setError] = useState<string | null>(null);

    const load = useCallback(() => {
        api<{ requests: ModelRequest[] }>(`/model-requests?employee=${employeeId}`)
            .then((r) => setRequests(r.requests))
            .catch((e: Error) => setError(e.message));
    }, [employeeId]);
    useEffect(load, [load]);

    async function decide(id: string, approved: boolean) {
        setError(null);
        try {
            await api(`/model-requests/${id}/decide`, {
                method: "POST",
                body: { approved, note: approved ? "Approved by the CEO." : "Not now." },
            });
            load();
            onChange();
        } catch (err) {
            setError((err as Error).message);
        }
    }

    if (!requests?.length && !error) return null;
    return (
        <section className="model-requests" aria-label="Model requests">
            <h3>Model requests</h3>
            <ErrorLine error={error} />
            <ul>
                {(requests ?? []).slice(0, 5).map((r) => (
                    <li key={r.id} data-status={r.status}>
                        <p>
                            <strong>
                                {r.from_model} to {r.to_model}
                            </strong>{" "}
                            <span className="meta">asked {when(r.created_at)}</span>
                        </p>
                        <p className="prose">{r.reason}</p>
                        {r.status === "pending" ? (
                            <div className="row-actions">
                                <span className="meta">
                                    Waiting for {r.approver_id ?? "you"}. You can decide now.
                                </span>
                                <button
                                    type="button"
                                    className="small"
                                    onClick={() => decide(r.id, true)}
                                >
                                    Approve
                                </button>
                                <button
                                    type="button"
                                    className="quiet small"
                                    onClick={() => decide(r.id, false)}
                                >
                                    Refuse
                                </button>
                            </div>
                        ) : (
                            <p className="meta">
                                {r.status === "approved" ? "Approved" : "Refused"} by {r.decided_by}
                                {r.new_version ? `, now version ${r.new_version}` : ""}
                                {r.decision_note ? `: ${r.decision_note}` : ""}
                            </p>
                        )}
                    </li>
                ))}
            </ul>
        </section>
    );
}

function EmployeeDetail({
    e,
    place,
    onChange,
    onEdit,
}: {
    e: Employee;
    place: Place | undefined;
    onChange: () => void;
    onEdit: (d: Detail) => void;
}) {
    const [detail, setDetail] = useState<Detail | null>(null);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        let live = true;
        setDetail(null);
        setError(null);
        api<Detail>(`/employees/${e.id}`)
            .then((d) => {
                if (live) setDetail(d);
            })
            .catch((err: Error) => {
                if (live) setError(err.message);
            });
        return () => {
            live = false;
        };
    }, [e.id, e.active_version]);

    async function toggle() {
        setError(null);
        try {
            await api(`/employees/${e.id}/${e.status === "paused" ? "resume" : "pause"}`, {
                method: "POST",
                body: {},
            });
            onChange();
        } catch (err) {
            setError((err as Error).message);
        }
    }

    function offboard() {
        const reason = window.prompt(
            `Offboard ${e.name}? They stop working now, their open tasks are cancelled, their ` +
                "reports move to their manager, and their team and leads are told.\n\n" +
                "Reason (optional, shared with the team):",
            "",
        );
        if (reason === null) return;
        setError(null);
        api(`/employees/${e.id}/offboard`, { method: "POST", body: { reason: reason.trim() } })
            .then(onChange)
            .catch((err: Error) => setError(err.message));
    }

    function remove() {
        if (
            !window.confirm(
                `Delete ${e.name} for good? Their past tasks and reports keep their name. ` +
                    "This cannot be undone.",
            )
        ) {
            return;
        }
        setError(null);
        api(`/employees/${e.id}`, { method: "DELETE" })
            .then(onChange)
            .catch((err: Error) => setError(err.message));
    }

    const v = detail?.active_version;
    const title = place?.title || (place?.is_co_ceo ? "Co-CEO" : "");
    return (
        <article className="person" aria-labelledby="person-name">
            <header className="person-head">
                <Avatar id={e.id} name={e.name} size="lg" />
                <div className="person-who">
                    <h2 id="person-name">{e.name}</h2>
                    <p className="meta">
                        {[title, place?.department].filter(Boolean).join(", ") || e.id}
                    </p>
                    <p className="meta">
                        {place ? `Reports to ${place.manager ?? "you"}. ` : ""}
                        Version {e.active_version || "none yet"}, created {when(e.created_at)}.
                    </p>
                </div>
                <span
                    className={
                        e.status === "offboarded"
                            ? "chip chip-gone"
                            : e.status === "paused"
                              ? "chip chip-held"
                              : "chip chip-on"
                    }
                >
                    {e.status === "offboarded"
                        ? "Offboarded"
                        : e.status === "paused"
                          ? "Paused"
                          : "Working"}
                </span>
            </header>
            <div className="person-pay">
                <div>
                    <span className="label">Model</span>
                    <span className="value">{v?.model ?? place?.model ?? "None yet"}</span>
                </div>
                <div>
                    <span className="label">Salary</span>
                    <span className="value">
                        {place && weekly(place) ? (
                            <>
                                {weekly(place)}{" "}
                                <span className="meta">
                                    (
                                    {Number(place.salary_usd).toLocaleString(undefined, {
                                        style: "currency",
                                        currency: "USD",
                                    })}{" "}
                                    {place.salary_period === "hour" ? "an hour" : "a year"})
                                </span>
                            </>
                        ) : (
                            "Not set"
                        )}
                    </span>
                </div>
                {place && (
                    <SalaryEditor
                        key={place.salary_usd ?? ""}
                        employeeId={e.id}
                        place={place}
                        onDone={onChange}
                    />
                )}
            </div>
            <div className="row-actions person-actions">
                <Link href={`/tasks?employee=${e.id}`}>Give it a task</Link>
                <Link href={`/conversations?participant=${e.id}`}>Conversations</Link>
                <Link href={`/brain?employee=${e.id}`}>See what it knows</Link>
                <span className="push" />
                {detail && (
                    <button type="button" className="quiet" onClick={() => onEdit(detail)}>
                        Change
                    </button>
                )}
                {e.status !== "offboarded" && (
                    <button type="button" className="quiet" onClick={toggle}>
                        {e.status === "paused" ? "Resume" : "Pause"}
                    </button>
                )}
                {e.status === "offboarded" ? (
                    <button type="button" className="danger" onClick={remove}>
                        Delete
                    </button>
                ) : (
                    <button type="button" className="danger" onClick={offboard}>
                        Offboard
                    </button>
                )}
            </div>
            <ErrorLine error={error} />
            {v ? (
                <dl className="facts person-facts">
                    <dt>Role</dt>
                    <dd>{v.role}</dd>
                    <dt>Instructions</dt>
                    <dd className="prose">{v.instructions || "None"}</dd>
                    <dt>Model</dt>
                    <dd>{v.model}</dd>
                    <dt>Tools</dt>
                    <dd>{v.tools.length ? v.tools.map((t) => t.tool).join(", ") : "None"}</dd>
                    <dt>Limits</dt>
                    <dd>
                        {v.max_steps ?? "default"} steps, ${v.max_cost_usd ?? "default"} per task
                    </dd>
                    <dt>Changed</dt>
                    <dd>
                        by {v.created_by} {when(v.created_at)}
                    </dd>
                </dl>
            ) : (
                !error && (
                    <p className="meta">{detail ? "No version published yet." : "Loading."}</p>
                )
            )}
            <ModelRequests employeeId={e.id} onChange={onChange} />
        </article>
    );
}

function selectedFromUrl(): string | null {
    if (typeof window === "undefined") return null;
    return new URLSearchParams(window.location.search).get("employee");
}

function placesOf(o: Org): Map<string, Place> {
    const name = new Map(o.people.map((p) => [p.id, p.name]));
    const dept = new Map(o.departments.map((d) => [d.id, d.name]));
    return new Map(
        o.people.map((p) => [
            p.id,
            {
                title: p.title,
                department: p.department_id ? (dept.get(p.department_id) ?? p.department_id) : null,
                manager: p.manager_id ? (name.get(p.manager_id) ?? p.manager_id) : null,
                is_co_ceo: p.is_co_ceo,
                model: p.model,
                salary_usd: p.salary_usd,
                salary_period: p.salary_period,
                weekly_salary_usd: p.weekly_salary_usd,
            },
        ]),
    );
}

export function EmployeesView({ initial }: { initial: Employee[] | null }) {
    const [employees, setEmployees] = useState<Employee[] | null>(initial);
    const [places, setPlaces] = useState<Map<string, Place>>(new Map());
    const [selected, setSelected] = useState<string | null>(null);
    const [filter, setFilter] = useState("");
    const [form, setForm] = useState<{ start: Draft; editing: boolean } | null>(null);
    const [error, setError] = useState<string | null>(null);

    const load = useCallback(() => {
        api<{ employees: Employee[] }>("/employees")
            .then((r) => {
                setEmployees(r.employees);
                setError(null);
            })
            .catch((e: Error) => setError(e.message));
        // The list works without the organisation; titles and managers are a bonus.
        api<Org>("/org")
            .then((o) => setPlaces(placesOf(o)))
            .catch(() => setPlaces(new Map()));
    }, []);
    useEffect(load, [load]);
    useEffect(() => setSelected(selectedFromUrl()), []);

    const select = (id: string) => {
        setSelected(id);
        setForm(null);
        const url = new URL(window.location.href);
        url.searchParams.set("employee", id);
        window.history.replaceState(null, "", url);
    };

    const shown = useMemo(() => {
        const q = filter.trim().toLowerCase();
        const all = [...(employees ?? [])].sort((a, b) => a.name.localeCompare(b.name));
        if (!q) return all;
        return all.filter(
            (e) =>
                e.name.toLowerCase().includes(q) ||
                e.id.includes(q) ||
                (places.get(e.id)?.title ?? "").toLowerCase().includes(q),
        );
    }, [employees, filter, places]);

    // The one in the URL, or the first in the list when nobody is picked yet.
    const current = employees?.find((e) => e.id === selected) ?? shown[0] ?? null;

    return (
        <>
            <header className="page-head">
                <div>
                    <h1>Employees</h1>
                    <p className="lede">
                        Who works for you: what each one is for, how it should work, and what it may
                        do on its own.
                    </p>
                </div>
                {!form && (
                    <button type="button" onClick={() => setForm({ start: EMPTY, editing: false })}>
                        New employee
                    </button>
                )}
            </header>
            <ErrorLine error={error} />
            {employees && employees.length === 0 && !form ? (
                <div className="rows empty">
                    No employees yet. Create the first one: give it a role, instructions and the
                    tools it may use.
                </div>
            ) : (
                <div className="split">
                    <aside className="people" aria-label="All employees">
                        <input
                            type="search"
                            value={filter}
                            onChange={(e) => setFilter(e.target.value)}
                            placeholder="Find someone"
                            aria-label="Find an employee"
                        />
                        <p className="meta people-count">
                            {employees ? `${employees.length} people` : "Loading."}
                        </p>
                        <ul className="people-list" aria-busy={employees === null}>
                            {shown.map((e) => {
                                const place = places.get(e.id);
                                return (
                                    <li key={e.id}>
                                        <button
                                            type="button"
                                            className="people-item"
                                            aria-current={current?.id === e.id ? "true" : undefined}
                                            onClick={() => select(e.id)}
                                        >
                                            <Avatar id={e.id} name={e.name} size="sm" />
                                            <span className="people-text">
                                                <span className="people-name">{e.name}</span>
                                                <span className="people-sub">
                                                    {place?.title ||
                                                        (place?.is_co_ceo ? "Co-CEO" : e.id)}
                                                </span>
                                            </span>
                                            {e.status === "paused" && (
                                                <span className="chip chip-held">Paused</span>
                                            )}
                                            {e.status === "offboarded" && (
                                                <span className="chip chip-gone">Left</span>
                                            )}
                                        </button>
                                    </li>
                                );
                            })}
                            {employees && shown.length === 0 && (
                                <li className="meta people-none">Nobody matches.</li>
                            )}
                        </ul>
                    </aside>
                    <section className="pane" aria-live="polite">
                        {form ? (
                            <EmployeeForm
                                key={form.editing ? form.start.id : "new"}
                                start={form.start}
                                editing={form.editing}
                                onDone={(id) => {
                                    load();
                                    select(id);
                                }}
                                onCancel={() => setForm(null)}
                            />
                        ) : current ? (
                            <EmployeeDetail
                                key={current.id}
                                e={current}
                                place={places.get(current.id)}
                                onChange={load}
                                onEdit={(dt) => {
                                    const v = dt.active_version;
                                    setForm({
                                        editing: true,
                                        start: {
                                            name: dt.employee.name,
                                            id: dt.employee.id,
                                            role: v?.role ?? "",
                                            instructions: v?.instructions ?? "",
                                            model: v?.model ?? "local-mock",
                                            tools: v?.tools.map((t) => t.tool) ?? [],
                                            max_steps: v?.max_steps ?? 10,
                                            max_cost_usd: v?.max_cost_usd ?? "0.50",
                                        },
                                    });
                                }}
                            />
                        ) : (
                            employees && (
                                <p className="meta pane-empty">
                                    Pick someone on the left to see who they are and what they may
                                    do.
                                </p>
                            )
                        )}
                    </section>
                </div>
            )}
        </>
    );
}
