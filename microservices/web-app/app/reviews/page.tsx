import type { Metadata } from "next";
import { type Review, ReviewsView } from "@/components/reviews";
import { realBackends } from "@/lib/api-client/grpc";
import { firstRead, pageReader } from "@/lib/api/http";
import { listReviews } from "@/lib/api/reviews";

export const metadata: Metadata = { title: "Weekly reports" };
export const dynamic = "force-dynamic";

export default async function ReviewsPage() {
    const first = await firstRead(() => listReviews(realBackends(), pageReader()));
    return <ReviewsView initial={(first?.reviews as unknown as Review[]) ?? null} />;
}
