import type { Metadata } from "next";
import { CompanyView, type Org } from "@/components/org";
import { realBackends } from "@/lib/api-client/grpc";
import { firstRead, pageReader } from "@/lib/api/http";
import { getOrg } from "@/lib/api/org";

export const metadata: Metadata = { title: "Company" };
export const dynamic = "force-dynamic";

export default async function CompanyPage() {
    const first = await firstRead(() => getOrg(realBackends(), pageReader()));
    return <CompanyView initial={(first as unknown as Org) ?? null} />;
}
