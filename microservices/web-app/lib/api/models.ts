// Model settings: the models employees may think with and the providers behind them. Keys and
// tokens go to the Model Gateway, which keeps them encrypted; they are never sent back.

import type { Backends } from "@/lib/api-client/grpc";
import { bad, type Caller, iso, str, tenant } from "@/lib/api/http";

type Msg = Record<string, unknown>;

export const PROVIDERS = {
    anthropic: "PROVIDER_KIND_ANTHROPIC",
    anthropic_token: "PROVIDER_KIND_ANTHROPIC_TOKEN",
    azure_ai_foundry: "PROVIDER_KIND_AZURE_AI_FOUNDRY",
    azure_openai: "PROVIDER_KIND_AZURE_OPENAI",
    openai: "PROVIDER_KIND_OPENAI",
} as const;
export type Provider = keyof typeof PROVIDERS;

const FROM_PB: Record<string, string> = Object.fromEntries(
    Object.entries(PROVIDERS).map(([k, v]) => [v, k]),
);

export function model(m: Msg) {
    return {
        name: m.name as string,
        provider: FROM_PB[m.provider as string] ?? "other",
        provider_model: (m.providerModel as string) ?? "",
        api_base: (m.apiBase as string) || null,
        api_version: (m.apiVersion as string) || null,
        key_hint: (m.keyHint as string) || null,
        built_in: Boolean(m.builtIn),
        added_by: (m.addedBy as string) || null,
        created_at: iso(m.createdAt),
    };
}

export async function listModels(b: Backends, c: Caller) {
    const r = await b.models.call<Msg>("ListModels", { tenant: tenant(c) });
    return { models: ((r.models as Msg[]) ?? []).map(model) };
}

export async function addModel(b: Backends, c: Caller, body: Msg) {
    const provider = str(body.provider, "provider", { required: true, max: 40 });
    if (!(provider in PROVIDERS)) {
        throw bad(`provider must be one of ${Object.keys(PROVIDERS).join(", ")}`);
    }
    const r = await b.models.call<Msg>("AddModel", {
        tenant: tenant(c),
        name: str(body.name, "name", { required: true, max: 63 }),
        provider: PROVIDERS[provider as Provider],
        providerModel: str(body.provider_model, "provider_model", { required: true, max: 200 }),
        apiBase: str(body.api_base, "api_base", { max: 500 }),
        apiVersion: str(body.api_version, "api_version", { max: 40 }),
        secret: str(body.secret, "secret", { required: true, max: 8192 }),
    });
    return model(r.model as Msg);
}

export async function removeModel(b: Backends, c: Caller, name: string) {
    await b.models.call<Msg>("RemoveModel", {
        tenant: tenant(c),
        name: str(name, "name", { required: true, max: 63 }),
    });
    return { removed: name };
}

export async function testModel(b: Backends, c: Caller, name: string) {
    // A real model call: give it longer than the usual deadline.
    const r = await b.models.call<Msg>(
        "TestModel",
        { tenant: tenant(c), name: str(name, "name", { required: true, max: 63 }) },
        { deadlineMs: 20_000 },
    );
    return {
        ok: Boolean(r.ok),
        reply: (r.reply as string) ?? "",
        error: (r.error as string) || null,
        latency_ms: (r.latencyMs as number) ?? 0,
    };
}
