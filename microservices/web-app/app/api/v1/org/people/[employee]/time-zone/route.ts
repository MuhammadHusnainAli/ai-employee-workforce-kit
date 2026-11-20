// Thin route: resolve the caller, read the input, call the handler, map errors.
import { realBackends as backends } from "@/lib/api-client/grpc";
import { body, caller, handle, json } from "@/lib/api/http";
import * as people from "@/lib/api/people";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ employee: string }> };

export async function POST(req: Request, ctx: Ctx): Promise<Response> {
    return handle(async () => {
        const c = caller(req);
        const { employee } = await ctx.params;
        return json(await people.setTimeZone(backends(), c, employee, await body(req)));
    });
}
