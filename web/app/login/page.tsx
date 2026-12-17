import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { api, SESSION_COOKIE } from "../_lib/api";
import { Icon, Logo, initials } from "../_components/ui";

export const dynamic = "force-dynamic";
export const metadata = { title: "Sign in" };

type Persona = { subject: string; display_name: string; org_key: string; org_name: string; title: string | null; roles: string[] | null };

const ROLE_LABEL: Record<string, string> = {
  org_admin: "Administrator", data_steward: "Data steward", operations_manager: "Operations manager",
  offering_lead: "Offering lead", leadership: "Leadership", auditor: "Auditor",
};

async function signIn(formData: FormData) {
  "use server";
  const result = await api<{ token: string; expires_in: number }>("/api/v1/auth/synthetic-login", {
    token: null, json: { subject: formData.get("subject"), org: formData.get("org") },
  });
  if (!result.ok) redirect(`/login?error=${encodeURIComponent(result.error.code)}`);
  (await cookies()).set(SESSION_COOKIE, result.data.token, {
    httpOnly: true, sameSite: "lax", path: "/", maxAge: result.data.expires_in,
    secure: process.env.OPS_MODE !== undefined && process.env.OPS_MODE !== "local-synthetic",
  });
  redirect("/");
}

export default async function Login({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const result = await api<{ personas: Persona[] }>("/api/v1/auth/personas", { token: null });
  const orgs = result.ok ? [...new Set(result.data.personas.map((p) => p.org_name))] : [];
  return (
    <div className="login">
      <div className="login-art">
        <div className="brand" style={{ padding: 0 }}><Logo size={40} /><div><b>Operations Intelligence</b><small>Service operations</small></div></div>
        <div>
          <h1>Evidence-backed decisions for IT service operations.</h1>
          <p>Bring incident and case data together, see which services need attention, investigate with cited evidence and measure whether interventions really worked.</p>
          <ul className="feature-list">
            <li><Icon name="chart" /> Portfolio health, backlog, SLA and demand trends with explicit cut-offs</li>
            <li><Icon name="search" /> Bounded AI investigation that proposes — people decide</li>
            <li><Icon name="target" /> Interventions tracked from decision to measured outcome</li>
            <li><Icon name="shield" /> Strict organization scoping, deny-by-default grants, full audit</li>
          </ul>
        </div>
        <svg viewBox="0 0 420 90" width="100%" aria-hidden="true" style={{ maxWidth: 460, opacity: .85 }}>
          {[22, 38, 30, 52, 44, 63, 58, 72, 66, 80].map((h, i) => <rect key={i} x={i * 42 + 4} y={90 - h} width="26" height={h} rx="5" fill={i === 9 ? "#60a5fa" : "rgba(147,180,248,.28)"} />)}
          <path d="M17 70 L59 55 L101 62 L143 40 L185 46 L227 28 L269 33 L311 18 L353 24 L395 9" fill="none" stroke="#93c5fd" strokeWidth="2.5" />
        </svg>
      </div>
      <div className="login-panel">
        <div style={{ maxWidth: 460, width: "100%" }}>
          <h2 style={{ fontSize: "1.5rem" }}>Sign in</h2>
          <p className="muted">Choose a synthetic identity. This local environment uses a development identity adapter — no real accounts, passwords or customer data.</p>
          {sp.expired && <div className="alert alert-warn"><Icon name="clock" /><div>Your session ended. Sign in again.</div></div>}
          {sp.error && <div className="alert alert-bad" role="alert"><Icon name="alert" /><div>Sign-in failed ({sp.error}).</div></div>}
          {!result.ok && <div className="alert alert-bad" role="status"><Icon name="alert" /><div>The identity service is unavailable. Check that the API is running.</div></div>}
          {orgs.map((org) => (
            <div key={org} className="section">
              <div className="eyebrow">{org}</div>
              <div className="stack" style={{ display: "grid", gap: ".5rem" }}>
                {result.ok && result.data.personas.filter((p) => p.org_name === org).map((p) => (
                  <form key={p.subject + p.org_key} action={signIn}>
                    <input type="hidden" name="subject" value={p.subject} />
                    <input type="hidden" name="org" value={p.org_key} />
                    <button className="persona" type="submit">
                      <span className="avatar" aria-hidden="true">{initials(p.display_name)}</span>
                      <span className="who"><b>{p.display_name}</b><span>{p.title}</span></span>
                      <span style={{ marginLeft: "auto" }} className="pill-row">{(p.roles ?? []).map((r) => <span key={r} className="badge b-info">{ROLE_LABEL[r] ?? r}</span>)}</span>
                    </button>
                  </form>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
