// Typed client for the TourMind API, generated from contracts/api/openapi.yaml (src/contracts/api.d.ts).
// Same origin: /api/* is proxied to FastAPI (next.config.mjs), so the session cookie is sent as is.
import createClient from "openapi-fetch";
import type { paths } from "@/contracts/api";

export const api = createClient<paths>({ baseUrl: "", credentials: "same-origin" });

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(typeof detail === "string" ? detail : `Eroare ${status}`);
  }
}

/** Plain JSON fetch for routes whose response is not typed in the contract yet (FastAPI `-> dict`). */
export async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: "same-origin",
    ...init,
    headers: { Accept: "application/json", ...(init?.headers ?? {}) },
  });
  const body = res.headers.get("content-type")?.includes("application/json") ? await res.json() : null;
  if (!res.ok) throw new ApiError(res.status, body?.detail ?? body);
  return body as T;
}
