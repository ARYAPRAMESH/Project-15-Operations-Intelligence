import Link from "next/link";
import { load, qs } from "../../../../_lib/api";
import { reasonText } from "../../../../_components/measures";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate, fmtHours } from "../../../../_components/ui";

export const metadata = { title: "Measure evidence" };

const LABEL: Record<string, string> = {
  opened: "Opened in window", closed: "Closed in window", backlog: "Open at cut-off", aged_backlog: "Aged open items", sla_met: "SLA met",
  sla_breached: "SLA breached", sla_excluded: "Excluded from SLA", open_breached: "Open and past target", reassigned: "Reassigned at least once",
};

export default async function Evidence({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const sp = await searchParams;
  const measure = sp.measure ?? "opened";
  const res = await load(`/api/v1/portfolio/metrics/${id}/evidence${qs({ measure, cursor: sp.cursor, limit: "50" })}`);
  if (!res.ok) return <><PageHeader eyebrow="Measure evidence" title="Evidence" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/portfolio">Executive dashboard</Link> / <Link href={`/portfolio/${d.offering.key}`}>{d.offering.name}</Link> / Evidence</nav>
      <PageHeader eyebrow={`Evidence · ${d.offering.name}`} title={`${LABEL[measure] ?? measure} · ${d.total}`}>
        The exact records behind this figure for the {d.window_days}-day window ending {fmtDate(d.cutoff, true)}, policy v{d.policy_version}. Stable order: opened time, then source ID.
      </PageHeader>
      <nav className="tabs" aria-label="Measures">{Object.entries(LABEL).map(([k, l]) => <Link key={k} href={`/portfolio/evidence/${id}?measure=${k}`} aria-current={k === measure ? "page" : undefined}>{l}</Link>)}</nav>
      <Card flush title={`${d.total} records`} sub="Restricted projection: identifiers, times and clock figures only">
        {d.items.length === 0 ? <Empty title="No contributing records" icon="search" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Source ID</th><th>Type</th><th>Priority</th><th>Opened</th><th>Closed</th><th className="num">Clock</th><th className="num">Paused</th><th className="num">Target</th><th>Detail</th></tr></thead>
            <tbody>{d.items.map((r: any) => (
              <tr key={r.id}>
                <th scope="row"><Link className="mono" href={`/work-items/${r.id}`}>{r.source_id}</Link></th>
                <td>{r.record_type}</td><td>{r.priority ?? <Badge tone="neutral">missing</Badge>}</td>
                <td className="nowrap small">{fmtDate(r.opened_at, true)}</td><td className="nowrap small">{r.closed_at ? fmtDate(r.closed_at, true) : "—"}</td>
                <td className="num">{r.clock_hours !== undefined ? fmtHours(r.clock_hours) : r.elapsed_hours !== undefined ? fmtHours(r.elapsed_hours) : r.age_hours !== undefined ? fmtHours(r.age_hours) : "—"}</td>
                <td className="num">{r.paused_hours ? fmtHours(r.paused_hours) : "—"}</td>
                <td className="num">{r.target_hours ? fmtHours(r.target_hours) : "—"}</td>
                <td className="small">{r.reason ? <Badge tone="neutral">{reasonText(r.reason)}</Badge> : r.transfers ? `${r.transfers} transfer${r.transfers > 1 ? "s" : ""}` : r.status ? r.status.replace(/_/g, " ") : ""}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
        {d.next_cursor && <div className="actions" style={{ padding: ".75rem 1rem" }}><Link className="btn" href={`/portfolio/evidence/${id}${qs({ measure, cursor: d.next_cursor })}`}>Next 50</Link></div>}
      </Card>
    </>
  );
}
