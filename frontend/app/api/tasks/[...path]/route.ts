import { makeProxyHandlers } from "@/lib/bff-proxy";

// /api/tasks/<anything> -> Django /api/v1/tasks/<anything>
const handlers = makeProxyHandlers("tasks");

export const GET = handlers.GET;
export const POST = handlers.POST;
export const PATCH = handlers.PATCH;
export const DELETE = handlers.DELETE;
