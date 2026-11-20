// Thin route: resolve the caller, read the input, call the handler, map errors.
import { realBackends as backends } from "@/lib/api-client/grpc";
import { body, caller, handle, json } from "@/lib/api/http";
import * as models from "@/lib/api/models";

export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
    return handle(async () => json(await models.listModels(backends(), caller(req))));
}

export async function POST(req: Request): Promise<Response> {
    return handle(async () => {
        const c = caller(req);
        return json(await models.addModel(backends(), c, await body(req)), 201);
    });
}
