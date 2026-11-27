"use client";
// Small shared pieces: status and trust marks, the person picker, error lines.

import { useEffect, useState } from "react";
import { currentActor, setActor, type TaskStatus } from "./api";

const STATUS_TEXT: Record<TaskStatus, string> = {
    queued: "Queued",
    running: "Working",
    waiting_human: "Waiting for you",
    completed: "Done",
    failed: "Failed",
    cancelled: "Cancelled",
};

export function Status({ value }: { value: TaskStatus }) {
    return <span className={`status status-${value}`}>{STATUS_TEXT[value] ?? value}</span>;
}

const TRUST_TEXT: Record<string, string> = {
    human_verified: "Confirmed by a person",
    system: "Recorded by the platform",
    observed: "Seen while working",
    external: "From outside",
};

export function Trust({ value }: { value: string }) {
    return (
        <span className={`trust trust-${value}`} title={TRUST_TEXT[value]}>
            {TRUST_TEXT[value] ?? value}
        </span>
    );
}

export function ErrorLine({ error }: { error: string | null }) {
    if (!error) return null;
    return (
        <p className="error" role="alert">
            {error}
        </p>
    );
}

/** Local development acts as one tenant; this names the person (sent as X-WFK-Actor). */
export function ActorPicker() {
    const [actor, setLocal] = useState("maria");
    useEffect(() => {
        setLocal(currentActor());
        const sync = () => setLocal(currentActor());
        window.addEventListener("wfk-actor", sync);
        return () => window.removeEventListener("wfk-actor", sync);
    }, []);
    return (
        <label className="actor">
            <span>Signed in as</span>
            <input
                value={actor}
                onChange={(e) => setLocal(e.target.value)}
                onBlur={() => setActor(actor.trim() || "maria")}
                onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                aria-label="Your name"
                maxLength={60}
            />
        </label>
    );
}

const AVATAR_TONES = ["#1d6b4a", "#6b4fbb", "#a86400", "#2b6c8f", "#8f3b5c", "#4f6b1d"];

/** A person's colour, fixed by their id: the same on their avatar and on the office floor. */
export function toneFor(id: string): string {
    let h = 0;
    for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    return AVATAR_TONES[h % AVATAR_TONES.length] ?? "#1d6b4a";
}

/** Up to two initials from a name. */
export function initialsOf(name: string): string {
    return (
        name
            .split(/\s+/)
            .filter(Boolean)
            .slice(0, 2)
            .map((w) => w[0]?.toUpperCase())
            .join("") || "?"
    );
}

/** A round mark with a person's initials, its colour fixed by their id. */
export function Avatar({
    id,
    name,
    size = "md",
}: {
    id: string;
    name: string;
    size?: "sm" | "md" | "lg";
}) {
    return (
        <span
            className={`avatar avatar-${size}`}
            style={{ background: toneFor(id) }}
            aria-hidden="true"
        >
            {initialsOf(name)}
        </span>
    );
}
