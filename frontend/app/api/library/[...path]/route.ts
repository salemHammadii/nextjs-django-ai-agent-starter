import { makeProxyHandlers } from "@/lib/bff-proxy";

// /api/library/<anything> -> Django /api/v1/library/<anything>
const handlers = makeProxyHandlers("library");

export const GET = handlers.GET;
export const POST = handlers.POST;
export const PATCH = handlers.PATCH;
export const DELETE = handlers.DELETE;
