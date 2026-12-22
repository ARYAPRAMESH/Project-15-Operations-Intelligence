import { redirect } from "next/navigation";
import { api, canOrg, flash, load, session } from "../../_lib/api";
import { Badge, Card, Empty, Flash, PageHeader, Unavailable, fmtDate, initials } from "../../_components/ui";

export const metadata = { title: "Administration" };

async function addMember(formData: FormData) {
  "use server";
  const result = await api("/api/v1/admin/memberships", { json: {
    subject: formData.get("subject"), display_name: formData.get("display_name"), title: formData.get("title"),
    role: formData.get("role") || undefined, scope_key: formData.get("scope_key") || undefined } });
  redirect(flash("/admin", result, `${formData.get("display_name")} added.`));
}

async function addGrant(formData: FormData) {
  "use server";
  const result = await api("/api/v1/admin/grants", { json: {
    principal_id: formData.get("principal_id"), role: formData.get("role"), scope_key: formData.get("scope_key") || undefined } });
  redirect(flash("/admin", result, "Grant added. It applies from the member's next request."));
}

async function revoke(formData: FormData) {
  "use server";
  const result = await api(`/api/v1/admin/grants/${formData.get("id")}`, { method: "PUT", json: {
    action: "revoke", expected_version: Number(formData.get("version")) } });
  redirect(flash("/admin", result, "Grant revoked. The next server request from that member is denied."));
}

async function addTeam(formData: FormData) {
  "use server";
  const result = await api("/api/v1/teams", { json: { key: formData.get("key"), name: formData.get("name"), kind: formData.get("kind") } });
  redirect(flash("/admin?tab=teams", result, `Team ${formData.get("name")} created.`));
}

export default async function Admin({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const s = await session();
  const sp = await searchParams;
  if (!canOrg(s, "admin.manage")) return <><PageHeader title="Administration" /><Unavailable error={{ code: "FORBIDDEN", message: "Your role does not include administration." }} /></>;
  const tab = sp.tab === "teams" ? "teams" : "members";
  const [members, offerings, teams] = await Promise.all([load("/api/v1/admin/memberships"), load("/api/v1/offerings"), load("/api/v1/teams")]);
  return (
    <>
      <PageHeader eyebrow="Governance" title="Administration">
        Manage who belongs to {s.organization.name} and what they may see and do. Grants are deny-by-default, never span organizations, and are version-bound.
      </PageHeader>
      <nav className="tabs" aria-label="Administration sections">
        <a href="/admin" aria-current={tab === "members" ? "page" : undefined}>Members and grants</a>
        <a href="/admin?tab=teams" aria-current={tab === "teams" ? "page" : undefined}>Team directory</a>
      </nav>
      <Flash searchParams={Promise.resolve(sp)} />
      {tab === "members" && (!members.ok ? <Unavailable error={members.error} /> : (
        <div className="grid g-main">
          <Card title={`${members.data.items.length} members`} flush>
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Member</th><th>Grants</th><th>Status</th></tr></thead>
              <tbody>{members.data.items.map((m: any) => (
                <tr key={m.id}>
                  <th scope="row"><div style={{ display: "flex", gap: ".6rem", alignItems: "center" }}><span className="avatar" style={{ width: 30, height: 30, fontSize: ".72rem" }} aria-hidden="true">{initials(m.display_name)}</span>
                    <span>{m.display_name}<span className="cell-sub">{m.title ?? m.subject}</span></span></div></th>
                  <td><div className="stack" style={{ display: "grid", gap: ".35rem" }}>{m.grants.length === 0 && <span className="muted small">No grants — no access</span>}
                    {m.grants.map((g: any) => (
                      <div key={g.id} style={{ display: "flex", gap: ".4rem", alignItems: "center", flexWrap: "wrap" }}>
                        <Badge tone={g.active ? "info" : "neutral"}>{g.label}</Badge>
                        <span className="small muted">{g.scope_type === "org" ? "organization" : g.scope_name}{g.valid_to ? ` · until ${fmtDate(g.valid_to, true)}` : ""}</span>
                        {g.active ? <form action={revoke} className="inline"><input type="hidden" name="id" value={g.id} /><input type="hidden" name="version" value={g.version} />
                          <button className="btn btn-sm btn-danger" type="submit" aria-label={`Revoke ${g.label} from ${m.display_name}`}>Revoke</button></form> : <Badge tone="revoked">revoked</Badge>}
                      </div>))}</div></td>
                  <td><Badge>{m.status}</Badge></td>
                </tr>))}</tbody>
            </table></div>
          </Card>
          <div className="stack">
            <Card title="Add member" sub="Synthetic identity in this environment">
              <form action={addMember} className="form">
                <label className="field">Display name<input name="display_name" required maxLength={120} /></label>
                <label className="field">Identity subject<input name="subject" required maxLength={120} placeholder="name@demo" /></label>
                <label className="field">Job title<input name="title" maxLength={120} /></label>
                <RoleScope roles={members.data.roles} offerings={offerings.ok ? offerings.data.items : []} optional />
                <button className="btn btn-primary" type="submit">Add member</button>
              </form>
            </Card>
            <Card title="Grant a role">
              <form action={addGrant} className="form">
                <label className="field">Member<select name="principal_id" required>{members.data.items.map((m: any) => <option key={m.id} value={m.id}>{m.display_name}</option>)}</select></label>
                <RoleScope roles={members.data.roles} offerings={offerings.ok ? offerings.data.items : []} />
                <button className="btn" type="submit">Add grant</button>
              </form>
            </Card>
          </div>
        </div>
      ))}
      {tab === "teams" && (!teams.ok ? <Unavailable error={teams.error} /> : (
        <div className="grid g-main">
          <Card title="Team directory" flush>
            {teams.data.items.length === 0 ? <Empty title="No teams yet" /> : (
              <div className="table-wrap"><table className="data">
                <thead><tr><th>Team</th><th>Type</th><th className="num">Owned offerings</th><th className="num">Resolver links</th><th className="num">Members</th></tr></thead>
                <tbody>{teams.data.items.map((t: any) => <tr key={t.key}><th scope="row">{t.name}<span className="cell-sub mono">{t.key}</span></th><td><Badge tone={t.kind === "resolver" ? "info" : "violet"}>{t.kind}</Badge></td><td className="num">{t.owned_offerings}</td><td className="num">{t.resolver_links}</td><td className="num">{t.members}</td></tr>)}</tbody>
              </table></div>
            )}
          </Card>
          <Card title="Create team">
            <form action={addTeam} className="form">
              <label className="field">Name<input name="name" required maxLength={120} /></label>
              <label className="field">Key<input name="key" required pattern="[a-z0-9-]+" maxLength={40} /></label>
              <label className="field">Type<select name="kind"><option value="resolver">Resolver</option><option value="support">Support</option></select></label>
              <button className="btn btn-primary" type="submit">Create team</button>
            </form>
          </Card>
        </div>
      ))}
    </>
  );
}

function RoleScope({ roles, offerings, optional }: { roles: { role: string; label: string }[]; offerings: any[]; optional?: boolean }) {
  return (
    <div className="form-row">
      <label className="field">Role<select name="role" required={!optional}>{optional && <option value="">No role yet</option>}{roles.map((r) => <option key={r.role} value={r.role}>{r.label}</option>)}</select></label>
      <label className="field">Scope<select name="scope_key"><option value="">Whole organization</option>{offerings.map((o: any) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>
    </div>
  );
}
