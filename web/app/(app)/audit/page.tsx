import Link from "next/link";
import { can, load, qs, session } from "../../_lib/api";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Audit trail" };

export default async function Audit({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const s = await session();
  const sp = await searchParams;
  if (!can(s, "audit.read")) return <><PageHeader title="Audit trail" /><Unavailable error={{ code: "FORBIDDEN", message: "Your role does not include audit access." }} /></>;
  const events = await load(`/api/v1/audit/events${qs({ target_type: sp.target_type, action: sp.action, cursor: sp.cursor, limit: "40" })}`);
  return (
    <>
      <PageHeader eyebrow="Governance" title="Audit trail">
        Append-only record of changes and denied access in {s.organization.name}. Entries cannot be edited or deleted — the database rejects it.
      </PageHeader>
      <Card title="Filter" className="section">
        <form className="filters" method="get">
          <label className="field">Target type<select name="target_type" defaultValue={sp.target_type ?? ""}><option value="">All</option>
            {["offering", "role_grant", "principal", "team", "import_batch", "finding", "decision", "intervention", "scenario", "operating_review", "connection"].map((t) => <option key={t}>{t}</option>)}</select></label>
          <label className="field">Action starts with<input name="action" defaultValue={sp.action} placeholder="e.g. grant." /></label>
          <button className="btn" type="submit">Apply</button><Link className="btn btn-ghost" href="/audit">Reset</Link>
        </form>
      </Card>
      {!events.ok ? <Unavailable error={events.error} /> : (
        <Card title="Events" sub="Newest first · correlation IDs link to API logs" flush className="section">
          {events.data.items.length === 0 ? <Empty title="No matching events" icon="shield" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>When (UTC)</th><th>Actor</th><th>Action</th><th>Target</th><th>Result</th><th>Policy</th><th>Correlation ID</th></tr></thead>
              <tbody>{events.data.items.map((e: any) => (
                <tr key={e.id}><td className="nowrap">{fmtDate(e.at, true)}</td><td>{e.actor ?? <Badge tone="violet">{e.actor_kind}</Badge>}</td>
                  <td className="mono">{e.action}</td><td>{e.target_type}<span className="cell-sub mono">{e.target_id?.slice(0, 13)}</span></td>
                  <td><Badge tone={e.result === "success" ? "ok" : e.result.startsWith("denied") ? "bad" : "warn"}>{e.result}</Badge></td>
                  <td className="mono small">{e.policy_version}</td><td className="mono small">{e.correlation_id ?? "—"}</td></tr>))}</tbody>
            </table></div>
          )}
          {events.data.next_cursor && <div style={{ padding: "1rem 1.2rem" }}><Link className="btn" href={`/audit${qs({ target_type: sp.target_type, action: sp.action, cursor: events.data.next_cursor })}`}>Older events →</Link></div>}
        </Card>
      )}
    </>
  );
}
