import { cookies } from "next/headers";
import { SESSION_COOKIE } from "../../../../_lib/api";

/* BFF download: the API re-checks the caller's CURRENT export grant and the expiry before returning the file. */
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const r = await fetch(new URL(`/api/v1/leadership/exports/${encodeURIComponent(id)}`, process.env.OPS_API_ORIGIN ?? "http://127.0.0.1:8000"),
    { headers: token ? { Authorization: `Bearer ${token}` } : {}, cache: "no-store" });
  if (!r.ok) {
    const e = await r.json().catch(() => ({ error: { code: `HTTP_${r.status}`, message: "Download failed." } }));
    return new Response(`Download refused: ${e.error?.code} — ${e.error?.message}`, { status: r.status, headers: { "Content-Type": "text/plain" } });
  }
  return new Response(await r.text(), { status: 200, headers: { "Content-Type": "text/csv", "Content-Disposition": r.headers.get("Content-Disposition") ?? "attachment",
    "X-Content-SHA256": r.headers.get("X-Content-SHA256") ?? "" } });
}
