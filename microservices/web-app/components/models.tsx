"use client";
// Model settings: the models employees may think with and the providers behind them. Keys and
// tokens go to the Model Gateway, which keeps them encrypted; this page never shows them again,
// only their last 4 characters.

import { useCallback, useEffect, useState } from "react";
import { api, when } from "./api";
import { ErrorLine } from "./bits";

export interface CatalogModel {
    name: string;
    provider: string;
    provider_model: string;
    api_base: string | null;
    api_version: string | null;
    key_hint: string | null;
    built_in: boolean;
    added_by: string | null;
    created_at: string | null;
}

const FALLBACK = ["local-mock", "claude-haiku", "claude-sonnet"];

/** The model names to choose from, from the catalog (the built-in three until it answers). */
export function useModelNames(): string[] {
    const [names, setNames] = useState<string[]>(FALLBACK);
    useEffect(() => {
        api<{ models: CatalogModel[] }>("/models")
            .then((r) => r.models.length && setNames(r.models.map((m) => m.name)))
            .catch(() => undefined);
    }, []);
    return names;
}

type Provider = "anthropic" | "anthropic_token" | "azure_ai_foundry" | "azure_openai" | "openai";

const PROVIDERS: Record<
    Provider,
    {
        label: string;
        model: string;
        modelHint: string;
        base?: "required" | "optional";
        baseHint?: string;
        version?: boolean;
        secret: string;
    }
> = {
    anthropic: {
        label: "Anthropic (API key)",
        model: "Model",
        modelHint: "claude-sonnet-5-5",
        secret: "API key",
    },
    anthropic_token: {
        label: "Anthropic (Claude auth token)",
        model: "Model",
        modelHint: "claude-sonnet-5-5",
        secret: "Auth token",
    },
    azure_ai_foundry: {
        label: "Azure AI Foundry",
        model: "Model or deployment",
        modelHint: "gpt-4o",
        base: "required",
        baseHint: "https://<resource>.services.ai.azure.com/models",
        secret: "API key",
    },
    azure_openai: {
        label: "Azure OpenAI",
        model: "Deployment",
        modelHint: "gpt4o-prod",
        base: "required",
        baseHint: "https://<resource>.openai.azure.com",
        version: true,
        secret: "API key",
    },
    openai: {
        label: "OpenAI or OpenAI-compatible",
        model: "Model",
        modelHint: "gpt-4o",
        base: "optional",
        baseHint: "Empty for OpenAI; https://... for a compatible endpoint",
        secret: "API key",
    },
};

const PROVIDER_LABEL: Record<string, string> = {
    ...Object.fromEntries(Object.entries(PROVIDERS).map(([k, v]) => [k, v.label])),
    other: "Other (config file)",
};

function AddModel({ onDone }: { onDone: () => void }) {
    const [provider, setProvider] = useState<Provider>("azure_ai_foundry");
    const [f, setF] = useState({
        name: "",
        provider_model: "",
        api_base: "",
        api_version: "",
        secret: "",
    });
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const kind = PROVIDERS[provider];
    const set = (k: keyof typeof f, v: string) => setF((x) => ({ ...x, [k]: v }));

    async function submit(e: React.FormEvent) {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
            await api("/models", { method: "POST", body: { provider, ...f } });
            setF({ name: "", provider_model: "", api_base: "", api_version: "", secret: "" });
            onDone();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    return (
        <form className="employee-form model-form" onSubmit={submit}>
            <h2>Add a model</h2>
            <div className="two">
                <label>
                    <span>Provider</span>
                    <select
                        value={provider}
                        onChange={(e) => setProvider(e.target.value as Provider)}
                    >
                        {(Object.keys(PROVIDERS) as Provider[]).map((p) => (
                            <option key={p} value={p}>
                                {PROVIDERS[p].label}
                            </option>
                        ))}
                    </select>
                </label>
                <label>
                    <span>Name employees will use</span>
                    <input
                        value={f.name}
                        onChange={(e) => set("name", e.target.value.toLowerCase())}
                        placeholder="gpt-4o-azure"
                        pattern="[a-z][a-z0-9._\\-]{1,62}"
                        title="Lowercase letters, digits, '.', '_' and '-', from a letter"
                        required
                    />
                </label>
            </div>
            <div className="two">
                <label>
                    <span>{kind.model}</span>
                    <input
                        value={f.provider_model}
                        onChange={(e) => set("provider_model", e.target.value)}
                        placeholder={kind.modelHint}
                        required
                    />
                </label>
                {kind.base && (
                    <label>
                        <span>Endpoint{kind.base === "optional" ? " (optional)" : ""}</span>
                        <input
                            value={f.api_base}
                            onChange={(e) => set("api_base", e.target.value)}
                            placeholder={kind.baseHint}
                            type="url"
                            required={kind.base === "required"}
                        />
                    </label>
                )}
            </div>
            <div className="two">
                <label>
                    <span>{kind.secret}</span>
                    <input
                        value={f.secret}
                        onChange={(e) => set("secret", e.target.value)}
                        type="password"
                        autoComplete="off"
                        required
                    />
                </label>
                {kind.version && (
                    <label>
                        <span>API version (optional)</span>
                        <input
                            value={f.api_version}
                            onChange={(e) => set("api_version", e.target.value)}
                            placeholder="2024-10-21"
                        />
                    </label>
                )}
            </div>
            <p className="meta">
                The {kind.secret === "API key" ? "API key" : "auth token"} goes to the Model
                Gateway, which stores it encrypted. It is never shown again; only its last 4
                characters are kept here.
            </p>
            <ErrorLine error={error} />
            <div className="row-actions">
                <button type="submit" disabled={busy}>
                    Add model
                </button>
            </div>
        </form>
    );
}

function ModelRow({ m, onChange }: { m: CatalogModel; onChange: () => void }) {
    const [test, setTest] = useState<{
        ok: boolean;
        reply: string;
        error: string | null;
        latency_ms: number;
    } | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<string | null>(null);

    async function run() {
        setBusy(true);
        setError(null);
        setTest(null);
        try {
            setTest(await api(`/models/${m.name}/test`, { method: "POST", body: {} }));
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setBusy(false);
        }
    }

    async function remove() {
        if (!window.confirm(`Remove ${m.name}? Its key is deleted from the gateway.`)) return;
        setBusy(true);
        setError(null);
        try {
            await api(`/models/${m.name}`, { method: "DELETE" });
            onChange();
        } catch (err) {
            setError((err as Error).message);
            setBusy(false);
        }
    }

    return (
        <li className="model-row">
            <div className="model-main">
                <span className="task-title">{m.name}</span>
                <span className="meta">
                    {PROVIDER_LABEL[m.provider] ?? m.provider} · {m.provider_model}
                    {m.api_base ? ` · ${m.api_base}` : ""}
                    {m.key_hint ? ` · key …${m.key_hint}` : ""}
                </span>
                {!m.built_in && m.added_by && (
                    <span className="meta">
                        Added by {m.added_by} {when(m.created_at)}
                    </span>
                )}
            </div>
            <span className={m.built_in ? "tag" : "tag tag-pay"}>
                {m.built_in ? "Built in" : "Added"}
            </span>
            <div className="row-actions">
                <button type="button" className="quiet small" disabled={busy} onClick={run}>
                    Test
                </button>
                {!m.built_in && (
                    <button type="button" className="danger small" disabled={busy} onClick={remove}>
                        Remove
                    </button>
                )}
            </div>
            {test && (
                <p className={test.ok ? "test-ok" : "test-bad"}>
                    {test.ok
                        ? `Answered in ${test.latency_ms} ms: "${test.reply.trim()}"`
                        : `Did not answer: ${test.error}`}
                </p>
            )}
            <ErrorLine error={error} />
        </li>
    );
}

export function ModelsView() {
    const [models, setModels] = useState<CatalogModel[] | null>(null);
    const [error, setError] = useState<string | null>(null);
    const load = useCallback(() => {
        api<{ models: CatalogModel[] }>("/models")
            .then((r) => {
                setModels(r.models);
                setError(null);
            })
            .catch((e: Error) => setError(e.message));
    }, []);
    useEffect(load, [load]);

    return (
        <>
            <header className="page-head">
                <div>
                    <h1>Settings</h1>
                    <p className="lede">
                        The models your employees can think with. Add providers such as Azure AI
                        Foundry, Azure OpenAI, Anthropic or any OpenAI-compatible endpoint, test
                        them, then pick them when hiring or changing an employee.
                    </p>
                </div>
            </header>
            <ErrorLine error={error} />
            <section className="section" aria-labelledby="models">
                <h2 id="models">Models</h2>
                <ul className="rows model-list" aria-busy={models === null}>
                    {(models ?? []).map((m) => (
                        <ModelRow key={m.name} m={m} onChange={load} />
                    ))}
                </ul>
            </section>
            <AddModel onDone={load} />
        </>
    );
}
