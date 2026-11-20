// Thin route: resolve the caller, read the input, call the handler, map errors.
import { realBackends as backends } from "@/lib/api-client/grpc";
import { caller, handle, json } from "@/lib/api/http";
import * as models from "@/lib/api/models";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ name: string }> };

export async function DELETE(req: Request, ctx: Ctx): Promise<Response> {
    return handle(async () => {
        const c = caller(req);
        const { name } = await ctx.params;
        return json(await models.removeModel(backends(), c, name));
    });
}
