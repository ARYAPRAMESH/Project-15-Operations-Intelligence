import { cookies } from "next/headers";
import { redirect } from "next/navigation";

/* Same-origin BFF client (ADR-02). The session token lives in an HttpOnly cookie
   and is forwarded server-side only; the browser never talks to the API directly. */

export const SESSION_COOKIE = "p15_session";
const ORIGIN = process.env.OPS_API_ORIGIN ?? "http://127.0.0.1:8000";

export type ApiError = { code: string; message: string; correlation_id?: string; [k: string]: unknown };
export type ApiResult<T> = { ok: true; status: number; data: T } | { ok: false; status: number; error: ApiError };

type Init = { method?: string; json?: unknown; form?: FormData; token?: string | null; headers?: Record<string, string> };

export async function api<T = any>(path: string, init: Init = {}): Promise<ApiResult<T>> {
  const token = init.token === undefined ? (await cookies()).get(SESSION_COOKIE)?.value : init.token;
  const headers: Record<string, string> = { ...(init.headers ?? {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (init.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(init.json); }
  if (init.form) body = init.form;
  try {
    const response = await fetch(new URL(path, ORIGIN), {
      method: init.method ?? (body ? "POST" : "GET"), headers, body, cache: "no-store", signal: AbortSignal.timeout(8000),
    });
    const text = await response.text();
    const parsed = text ? JSON.parse(text) : {};
    if (response.ok) return { ok: true, status: response.status, data: parsed as T };
    return { ok: false, status: response.status, error: parsed.error ?? { code: `HTTP_${response.status}`, message: "Request failed." } };
  } catch {
    return { ok: false, status: 503, error: { code: "API_UNAVAILABLE", message: "The Operations Intelligence API is unavailable." } };
  }
}

/** Fetch for a page: redirect to sign-in when the session is missing or expired. */
export async function load<T = any>(path: string): Promise<ApiResult<T>> {
  const result = await api<T>(path);
  if (!result.ok && result.status === 401) redirect("/login?expired=1");
  return result;
}

export type Session = {
  principal: { id: string; display_name: string; subject: string };
  organization: { id: string; key: string; name: string };
  roles: { role: string; label: string }[];
  grants: { id: string; role: string; scope_type: string; scope_key: string | null; version: number }[];
  offering_scope: "organization" | "restricted";
  capabilities: string[];
  org_capabilities?: string[];
};

export async function session(): Promise<Session> {
  const result = await load<Session>("/api/v1/session");
  if (!result.ok) redirect(`/login?error=${encodeURIComponent(result.error.code)}`);
  return result.data;
}

export const can = (s: Session, cap: string) => s.capabilities.includes(cap);
/** Capability conferred by an organization-level grant (needed for organization-wide operations). */
export const canOrg = (s: Session, cap: string) => (s.org_capabilities ?? []).includes(cap);

/** Build a redirect target that carries a flash message back to the page. */
export function flash(path: string, result: ApiResult<any>, okMessage: string): string {
  const sep = path.includes("?") ? "&" : "?";
  if (result.ok) return `${path}${sep}ok=${encodeURIComponent(okMessage)}`;
  const e = result.error;
  return `${path}${sep}error=${encodeURIComponent(e.code)}&msg=${encodeURIComponent(e.message ?? "")}${e.correlation_id ? `&cid=${e.correlation_id}` : ""}`;
}

export function qs(params: Record<string, string | undefined | null>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : "";
}
