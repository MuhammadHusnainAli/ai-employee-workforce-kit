import type { Metadata } from "next";
import { ModelsView } from "@/components/models";

export const metadata: Metadata = { title: "Settings" };
export const dynamic = "force-dynamic";

export default function SettingsPage() {
    return <ModelsView />;
}
