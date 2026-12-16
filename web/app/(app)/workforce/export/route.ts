import { cookies } from "next/headers";
import { SESSION_COOKIE } from "../../../_lib/api";

/* BFF download: the API removes named detail server-side according to the caller's grants. */
export async function GET() {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const r = await fetch(new URL("/api/v1/workforce/export.csv", process.env.OPS_API_ORIGIN ?? "http://127.0.0.1:8000"),
    { headers: token ? { Authorization: `Bearer ${token}` } : {}, cache: "no-store" });
  return new Response(await r.text(), { status: r.status, headers: { "Content-Type": r.headers.get("Content-Type") ?? "text/plain",
    "Content-Disposition": r.headers.get("Content-Disposition") ?? "inline" } });
}
