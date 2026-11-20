// Thin route: resolve the caller, read the input, call the handler, map errors.
import { realBackends as backends } from "@/lib/api-client/grpc";
import { body, caller, handle, json } from "@/lib/api/http";
import * as reviews from "@/lib/api/reviews";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ id: string; employee: string }> };

export async function POST(req: Request, ctx: Ctx): Promise<Response> {
    return handle(async () => {
        const c = caller(req);
        const { id, employee } = await ctx.params;
        return json(await reviews.decideReport(backends(), c, id, employee, await body(req)));
    });
}
