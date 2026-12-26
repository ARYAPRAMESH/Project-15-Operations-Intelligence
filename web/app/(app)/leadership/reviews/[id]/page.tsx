import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../../_lib/api";
import { BarChart } from "../../../../_components/charts";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate, fmtPct } from "../../../../_components/ui";

export const metadata = { title: "Operating review" };

async function approve(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api(`/api/v1/leadership/reviews/${id}/approve`, { json: { note: f.get("note"), expected_version: Number(f.get("v")) } });
  redirect(flash(`/leadership/reviews/${id}`, r, "Review approved. It can no longer change."));
}
async function exportCsv(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api<any>(`/api/v1/leadership/reviews/${id}/exports`, { json: { columns: f.getAll("col").map(String) } });
  redirect(flash(`/leadership/reviews/${id}`, r, r.ok ? `Export ready (${r.data.columns.length} columns${r.data.removed_columns.length ? `; removed: ${r.data.removed_columns.join(", ")}` : ""}).` : ""));
}

const ratio = (r: any) => (r?.value === null || r?.value === undefined ? <span className="muted small">unavailable{r?.reason ? ` · ${r.reason.replace(/_/g, " ")}` : ""}</span>
  : <>{fmtPct(r.value)} <span className="cell-sub">{r.numerator} / {r.denominator}</span></>);

export default async function Review({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/leadership/reviews/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Operating review" title="Operating review" /><Unavailable error={res.error} /></>;
  const { review: r, scenarios, exports, export_columns, rules_version, can_approve, can_export } = res.data;
  const card = r.scorecard;
  const tot = card.rows.reduce((a: any, x: any) => ({ opened: a.opened + x.opened, closed: a.closed + x.closed, backlog: a.backlog + x.backlog }), { opened: 0, closed: 0, backlog: 0 });
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/leadership/reviews">Operating reviews</Link> / {r.cadence}</nav>
      <PageHeader eyebrow={`Operating review · ${r.cadence}`} title={r.title} actions={<Badge tone={r.state === "approved" ? "ok" : "warn"}>{r.state === "approved" ? "Approved" : "Draft"}</Badge>}>
        Cut-off {fmtDate(r.cutoff, true)} · {r.window_days}-day window · policy v{card.policy.version} ({card.policy.provenance}) · scope {r.scope.join(", ")} · prepared by {r.created_by_name}
      </PageHeader>
      <Flash searchParams={searchParams} />
      {r.state === "approved" && <div className="alert alert-ok section"><Icon name="check" /><div>Approved by <b>{r.approved_by_name}</b> on {fmtDate(r.approved_at, true)}: “{r.approval_note}”. Scope, cut-off and figures are frozen.</div></div>}
      <div className="alert alert-info section"><Icon name="info" /><div>{card.eligibility}</div></div>
      <div className="grid g-main section">
        <Card title="Opened and closed by offering" sub={`${tot.opened} opened · ${tot.closed} closed · ${tot.backlog} in backlog at cut-off`}>
          <BarChart label="Opened per offering" height={180} data={card.rows.map((x: any) => ({ label: x.offering.split(" ")[0], value: x.opened, color: "#2563eb" }))} />
        </Card>
        <Card title="Interventions at cut-off">
          <ul className="list">{Object.entries(card.interventions).map(([k, v]) => <li key={k}><span className="small">{k.replace("_", " ")}</span><b>{String(v)}</b></li>)}</ul>
          {scenarios.length > 0 && <><div className="divider" /><b className="small">Attached scenarios</b>
            <ul className="list">{scenarios.map((s: any) => <li key={s.id}><Link className="small" href={`/leadership/scenarios/${s.scenario_id}?b=${s.version}`}>{s.title} · v{s.version}</Link>
              <span className="small">{s.baseline.gap} → <b>{s.totals.gap}</b> unserved</span></li>)}</ul></>}
        </Card>
      </div>
      <Card flush title="Scorecard" sub={`Frozen at preparation · data freshness: ${card.freshness.status}`} className="section">
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Offering</th><th className="num">Opened</th><th className="num">Closed</th><th className="num">Backlog</th><th className="num">Aged</th><th>SLA compliance</th><th>Reassignment</th><th className="num">Signals</th></tr></thead>
          <tbody>{card.rows.map((x: any) => (
            <tr key={x.offering_key}><th scope="row">{x.offering}</th><td className="num">{x.opened}</td><td className="num">{x.closed}</td><td className="num">{x.backlog}</td><td className="num">{x.aged_backlog}</td>
              <td>{ratio(x.sla_compliance)}</td><td>{ratio(x.reassignment_rate)}</td><td className="num">{x.signals_raised ? <Badge tone="warn">{x.signals_raised}</Badge> : 0}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>
      <div className="grid g2">
        {can_approve ? (
          <Card title="Approve review">
            <form action={approve} className="form"><input type="hidden" name="id" value={r.id} /><input type="hidden" name="v" value={r.version} />
              <label className="field">Approval note<textarea name="note" rows={2} required minLength={5} /></label>
              <button className="btn btn-primary" type="submit">Approve</button></form>
          </Card>
        ) : r.state === "draft" && <Card title="Approval"><p className="small muted" style={{ margin: 0 }}>Waiting for leadership approval.</p></Card>}
        {can_export && (
          <Card title="Export CSV" sub={`Rules ${rules_version} · allowed columns only · expires after 24 hours`}>
            <form action={exportCsv} className="form"><input type="hidden" name="id" value={r.id} />
              <div className="grid g2">{export_columns.map((c: string) => <label key={c} className="choice"><input type="checkbox" name="col" value={c} defaultChecked /> {c.replace(/_/g, " ")}</label>)}</div>
              <button className="btn btn-primary" type="submit">Create export</button></form>
            <p className="small muted" style={{ marginBottom: 0 }}>PDF export is a recorded optional enhancement; CSV is the approved format.</p>
          </Card>
        )}
        <Card title="Exports" sub="Each download re-checks your current authorization">
          {exports.length === 0 ? <p className="small muted" style={{ margin: 0 }}>No exports yet.</p> : (
            <ul className="list">{exports.map((e: any) => (
              <li key={e.id} style={{ alignItems: "flex-start" }}><span className="small">{e.requested_by} · {fmtDate(e.created_at, true)}<span className="cell-sub">{e.columns.length} columns{e.removed_columns.length ? ` · removed ${e.removed_columns.join(", ")}` : ""} · sha256 {e.sha256.slice(0, 12)}… · expires {fmtDate(e.expires_at, true)}</span></span>
                <a className="btn btn-sm" href={`/leadership/exports/${e.id}`}>Download</a></li>
            ))}</ul>
          )}
        </Card>
      </div>
    </>
  );
}
