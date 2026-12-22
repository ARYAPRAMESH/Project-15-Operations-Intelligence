import Link from "next/link";
import { load } from "../../_lib/api";
import { Meter } from "../../_components/charts";
import { Badge, Card, Empty, Kpi, PageHeader, Unavailable, fmtDate, fmtNum, fmtPct } from "../../_components/ui";

export const metadata = { title: "Data quality" };

export default async function Quality() {
  const res = await load("/api/v1/intake/reconciliation");
  if (!res.ok) return <><PageHeader eyebrow="Operational data" title="Data quality and reconciliation" /><Unavailable error={res.error} /></>;
  const { quality: q, conflicts, batches, event_coverage } = res.data;
  const pct = (n: number) => (q.records ? n / q.records : null);
  const issues = [
    { label: "Missing priority", n: q.missing_priority, why: "Excluded from priority-target metrics" },
    { label: "Resolver not mapped to a team", n: q.unmapped_resolver, why: "Shown raw; excluded from team metrics" },
    { label: "No resolver supplied", n: q.missing_resolver, why: "Treated as unassigned" },
    { label: "Closure time inferred", n: q.closed_at_inferred, why: "Closed without closed_at; update time used and flagged" },
  ];
  const orgWide = res.data.scope === "organization";
  const balanced = batches.filter((b: any) => b.reconciled).length;
  return (
    <>
      <PageHeader eyebrow="Operational data" title="Data quality and reconciliation">
        How complete and trustworthy the accepted data is. Quality gaps are shown explicitly so downstream metrics can mark results as
        unavailable rather than silently treating missing data as zero.
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label="Accepted records" value={fmtNum(q.records)} icon="layers" foot={`As of ${fmtDate(res.data.as_of, true)}`} />
        <Kpi label="Batches reconciled" value={orgWide ? `${balanced}/${batches.length}` : "—"} icon="target" tone="teal" foot={orgWide ? "Every row has one outcome" : "Organization-level quality access only"} />
        <Kpi label="Held conflicts" value={fmtNum(conflicts.length)} icon="flag" tone="amber" foot="Equal-version contradictions" />
        <Kpi label="Orphan events" value={orgWide ? fmtNum(q.orphan_events) : "—"} icon="activity" tone="violet" foot={orgWide ? "Events with no matching record yet" : "Organization-level quality access only"} />
      </div>
      <div className="grid g2 section">
        <Card title="Completeness" sub="Share of accepted records affected">
          <ul className="list">{issues.map((i) => (
            <li key={i.label} style={{ display: "grid", gap: ".35rem" }}>
              <span style={{ display: "flex", justifyContent: "space-between" }}><b>{i.label}</b><span>{fmtNum(i.n)} · {fmtPct(pct(i.n))}</span></span>
              <Meter label={i.label} value={pct(i.n)} color={i.n ? "#d97706" : "#0f9d8a"} max={0.1} />
              <span className="small muted">{i.why}</span>
            </li>
          ))}</ul>
        </Card>
        <Card title="Event coverage" sub="Periods for which the assignment/status event feed is complete">
          {!orgWide ? <Empty title="Organization-level view" icon="activity">Event-feed coverage spans every offering and is shown to organization-level quality readers only.</Empty> : event_coverage.length === 0 ? <Empty title="No event coverage" icon="activity">Transfer and reassignment metrics will be unavailable.</Empty> : (
            <ul className="list">{event_coverage.map((c: any, i: number) => (
              <li key={i}><span><b>{fmtDate(c.covered_from)} → {fmtDate(c.covered_to)}</b><span className="cell-sub">{c.namespace}</span></span>
                <Badge tone="ok">{Math.round((new Date(c.covered_to).getTime() - new Date(c.covered_from).getTime()) / 864e5)} days</Badge></li>
            ))}</ul>
          )}
          <p className="small muted">Outside these windows, event-based measures are reported as unavailable rather than zero.</p>
        </Card>
      </div>
      <Card flush title="Held for steward review" sub="Same provider version, different content. The accepted record is unchanged; a newer source version resolves the hold." >
        {conflicts.length === 0 ? <Empty title="No held conflicts" icon="check" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Record</th><th>Offering</th><th>Provider version</th><th>Accepted status</th><th>Held status</th><th>Received</th></tr></thead>
            <tbody>{conflicts.map((c: any) => (
              <tr key={c.id}>
                <th scope="row"><Link className="mono" href={`/work-items/${c.record_id}`}>{c.source_id}</Link><span className="cell-sub">{c.record_type}</span></th>
                <td>{c.offering}</td><td className="nowrap small">{fmtDate(c.provider_version, true)}</td>
                <td><Badge tone="ok">{c.accepted_status.replace(/_/g, " ")}</Badge></td><td><Badge tone="warn">{c.held_status.replace(/_/g, " ")}</Badge></td>
                <td className="nowrap small">{fmtDate(c.ingested_at, true)}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
      {orgWide && <Card flush title="Batch reconciliation" sub="Input rows = accepted + replayed + historical + held + rejected" className="section">
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Batch</th><th>Type</th><th className="num">Rows</th><th className="num">Accepted</th><th className="num">Replayed</th><th className="num">History</th><th className="num">Held</th><th className="num">Rejected</th><th>Check</th></tr></thead>
          <tbody>{batches.map((b: any) => { const c = b.counts ?? {}; return (
            <tr key={b.id}>
              <th scope="row"><Link href={`/intake/${b.id}`}>{b.filename}</Link><span className="cell-sub">{b.profile_name}</span></th>
              <td>{b.record_type.replace("_", " ")}</td><td className="num">{fmtNum(b.row_count)}</td>
              {["accepted", "replayed", "historical", "conflicting", "rejected"].map((k) => <td key={k} className="num">{b.counts ? fmtNum(c[k] ?? 0) : "—"}</td>)}
              <td>{b.state !== "committed" ? <Badge tone="info">{b.state}</Badge> : b.reconciled ? <Badge tone="ok">balanced</Badge> : <Badge tone="bad">mismatch</Badge>}</td>
            </tr>); })}</tbody>
        </table></div>
      </Card>}
    </>
  );
}
