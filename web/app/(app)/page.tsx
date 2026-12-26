import Link from "next/link";
import { can, canOrg, load, session } from "../_lib/api";
import { Badge, Card, Icon, Kpi, PageHeader, Unavailable, fmtDate } from "../_components/ui";

export const metadata = { title: "Home" };

export default async function Home() {
  const s = await session();
  const [offerings, teams] = await Promise.all([
    can(s, "registry.read") ? load("/api/v1/offerings") : Promise.resolve(null),
    can(s, "registry.read") ? load("/api/v1/teams") : Promise.resolve(null),
  ]);
  const items = offerings?.ok ? offerings.data.items : [];
  const critical = items.filter((o: any) => o.criticality === "critical").length;
  const scheduled = items.filter((o: any) => o.next_change_at).length;
  const hour = new Date().getUTCHours();
  return (
    <>
      <PageHeader eyebrow={s.organization.name} title={`Good ${hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening"}, ${s.principal.display_name.split(" ")[0]}`}>
        Your workspace shows only the capabilities your role grants. Every change you make is versioned and audited.
      </PageHeader>
      {offerings && !offerings.ok && <Unavailable error={offerings.error} />}
      {can(s, "registry.read") && (
        <div className="grid g4">
          <Kpi label="Services in scope" value={items.length} icon="layers" foot={s.offering_scope === "organization" ? "Organization-wide" : "Assigned offerings only"} />
          <Kpi label="Critical services" value={critical} icon="alert" tone="rose" foot="By current criticality" />
          <Kpi label="Teams" value={teams?.ok ? teams.data.items.length : "—"} icon="users" tone="teal" foot="Support and resolver groups" />
          <Kpi label="Scheduled ownership changes" value={scheduled} icon="calendar" tone="amber" foot="Future-dated transfers" />
        </div>
      )}
      <div className="grid g-main section">
        <Card title="Start here" sub="Shortcuts for your role">
          <div className="grid g2">
            {can(s, "registry.read") && <Shortcut href="/services" icon="layers" title="Service portfolio" text="Offerings, effective ownership, resolver teams and history as of any date." />}
            {can(s, "portfolio.read") && <Shortcut href="/portfolio" icon="chart" title="Executive dashboard" text="Demand, SLA compliance, backlog age and rule-based signals with evidence." />}
            {(can(s, "investigations.run") || can(s, "findings.read")) && <Shortcut href="/investigations" icon="search" title="Investigations" text="AI-assisted, evidence-cited findings that wait for human review." />}
            {can(s, "records.read") && <Shortcut href="/incidents" icon="alert" title="Incidents and cases" text="Explore accepted synthetic work items with full observation history." />}
            {canOrg(s, "intake.manage") && <Shortcut href="/intake" icon="upload" title="Data intake" text="Stage, preview and commit CSV/XLSX extracts through versioned profiles." />}
            {canOrg(s, "admin.manage") && <Shortcut href="/admin" icon="users" title="Administration" text="Members, role grants and teams. Grant changes take effect on the next request." />}
            {can(s, "audit.read") && <Shortcut href="/audit" icon="shield" title="Audit trail" text="Append-only record of every change and denied access with correlation IDs." />}
            {(can(s, "system.read") || can(s, "admin.manage")) && <Shortcut href="/system" icon="server" title="System status" text="Runtime health, worker heartbeat and schema revision." />}
          </div>
        </Card>
        <Card title="Your access" sub="Active role grants resolved by the server">
          <ul className="list">
            {s.grants.map((g) => (
              <li key={g.id}><span>{s.roles.find((r) => r.role === g.role)?.label ?? g.role}</span>
                <Badge tone={g.scope_type === "org" ? "info" : "violet"}>{g.scope_type === "org" ? "Whole organization" : `Offering: ${g.scope_key}`}</Badge></li>
            ))}
            {s.grants.length === 0 && <li className="muted">No active grants — access is denied by default.</li>}
          </ul>
        </Card>
      </div>
      {can(s, "registry.read") && items.length > 0 && (
        <Card title="Services at a glance" sub="Current owner and criticality" flush className="section">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Service</th><th>Owner team</th><th>Criticality</th><th className="num">Resolver teams</th><th>Owner since</th></tr></thead>
            <tbody>{items.map((o: any) => (
              <tr key={o.key}><th scope="row"><Link href={`/services/${o.key}`}>{o.name}</Link></th><td>{o.owner_team_name ?? "—"}</td>
                <td><Badge>{o.criticality ?? "unknown"}</Badge></td><td className="num">{o.resolver_count}</td><td>{fmtDate(o.owner_since)}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      )}
    </>
  );
}

function Shortcut({ href, icon, title, text }: { href: string; icon: string; title: string; text: string }) {
  return (
    <Link href={href} className="card" style={{ display: "flex", gap: ".8rem", boxShadow: "none", color: "inherit" }}>
      <span className="icon-tile tile-blue" style={{ width: 38, height: 38, borderRadius: 10, display: "grid", placeItems: "center", flex: "none" }}><Icon name={icon} /></span>
      <span><b>{title}</b><span className="cell-sub">{text}</span></span>
    </Link>
  );
}
