import type { Metadata } from "next";
import { type OfficeOrg, OfficeView } from "@/components/office";
import { realBackends } from "@/lib/api-client/grpc";
import { firstRead, pageReader } from "@/lib/api/http";
import { getOrg } from "@/lib/api/org";

export const metadata: Metadata = { title: "Office" };
export const dynamic = "force-dynamic";

export default async function OfficePage({
    searchParams,
}: {
    searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
    const demo = "demo" in (await searchParams);
    const first = demo ? null : await firstRead(() => getOrg(realBackends(), pageReader()));
    return <OfficeView initial={(first as unknown as OfficeOrg) ?? null} demo={demo} />;
}
