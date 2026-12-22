import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { Badge, Card, Flash, PageHeader, SyntheticNotice, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Measurement policy" };
const PRI = ["P1", "P2", "P3", "P4"];

async function newVersion(formData: FormData) {
  "use server";
  const targets: Record<string, Record<string, number>> = { incident: {}, case: {} };
  for (const t of ["incident", "case"]) for (const p of PRI) targets[t][p] = Number(formData.get(`${t}_${p}`));
  const result = await api("/api/v1/portfolio/policies", { json: {
    expected_version: Number(formData.get("expected_version")), targets, note: formData.get("note") || undefined,
    rules: { min_denominator: Number(formData.get("min_denominator")), freshness_hours: Number(formData.get("freshness_hours")) },
  } });
  redirect(flash("/portfolio/policy", result, "New synthetic policy version is now current. Stored review briefs keep their original version."));
}

export default async function Policy({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const res = await load("/api/v1/portfolio/policies");
  if (!res.ok) return <><PageHeader eyebrow="Portfolio intelligence" title="Measurement policy" /><Unavailable error={res.error} /></>;
  const [cur, ...older] = res.data.items;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/portfolio">Executive dashboard</Link> / Measurement policy</nav>
      <PageHeader eyebrow="Portfolio intelligence" title="Measurement policy" actions={<Badge tone="synthetic">{cur.provenance === "synthetic" ? "Synthetic configuration" : "Approved production policy"}</Badge>}>
        The versioned rules every measure uses: SLA targets by record type and priority, the pause rule, the clock, minimum samples and signal thresholds.
        Changing it creates a new version; earlier snapshots and briefs keep the version they were computed with.
      </PageHeader>
      <SyntheticNotice><b>{cur.label}.</b> These targets were configured for demonstration with synthetic data and must not be read as approved service levels.</SyntheticNotice>
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g-main section">
        <Card title={`Version ${cur.version} · current`} sub={`Since ${fmtDate(cur.created_at, true)}${cur.created_by ? ` by ${cur.created_by}` : " (seeded)"}`}>
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Target (hours)</th>{PRI.map((p) => <th key={p} className="num">{p}</th>)}</tr></thead>
            <tbody>{["incident", "case"].map((t) => <tr key={t}><th scope="row">{t === "incident" ? "Incidents" : "Cases"}</th>{PRI.map((p) => <td key={p} className="num">{cur.targets[t]?.[p] ?? "—"}</td>)}</tr>)}</tbody>
          </table></div>
          <dl className="kv section">
            <dt>Clock</dt><dd>Elapsed 24×7 ({cur.timezone}) minus paused time</dd>
            <dt>Pause rule</dt><dd>{cur.pause_statuses.length ? `Clock stops while status is ${cur.pause_statuses.join(", ").replace(/_/g, " ")}; needs event coverage` : "No pauses"}</dd>
            <dt>Minimum sample</dt><dd>{cur.rules.min_denominator} items — below this a measure is unavailable</dd>
            <dt>Freshness</dt><dd>Stale when the latest source update is over {cur.rules.freshness_hours} h before the cut-off</dd>
            <dt>Demand rule</dt><dd>Raise when opened ≥ ×{cur.rules.demand_ratio} the prior window</dd>
            <dt>SLA rule</dt><dd>Raise when compliance drops ≥ {Math.round(cur.rules.sla_drop_pts * 100)} pts</dd>
            <dt>Aged backlog</dt><dd>Raise when ≥ {Math.round(cur.rules.aged_backlog_share * 100)}% of open items are older than {cur.rules.aged_backlog_days} days</dd>
            <dt>Reassignment</dt><dd>Raise when ≥ {Math.round(cur.rules.reassignment_rate * 100)}% of closed items were reassigned</dd>
          </dl>
          {cur.note && <p className="small muted">{cur.note}</p>}
        </Card>
        {res.data.can_manage ? (
          <Card title="Publish a new version" sub="Synthetic configuration only">
            <form action={newVersion} className="form">
              <input type="hidden" name="expected_version" value={cur.version} />
              {["incident", "case"].map((t) => (
                <fieldset key={t} className="form-row" style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">{t === "incident" ? "Incident" : "Case"} targets (hours)</legend>
                  {PRI.map((p) => <label key={p} className="field">{p}<input type="number" min={1} max={10000} step="any" name={`${t}_${p}`} defaultValue={cur.targets[t]?.[p]} required /></label>)}
                </fieldset>
              ))}
              <div className="form-row">
                <label className="field">Minimum sample<input type="number" name="min_denominator" min={1} max={1000} defaultValue={cur.rules.min_denominator} /></label>
                <label className="field">Freshness (h)<input type="number" name="freshness_hours" min={1} max={2000} defaultValue={cur.rules.freshness_hours} /></label>
              </div>
              <label className="field">Reason for change<input name="note" maxLength={300} placeholder="e.g. align P2 incident target with pilot" required /></label>
              <button className="btn btn-primary" type="submit">Publish version {cur.version + 1}</button>
            </form>
          </Card>
        ) : <Card title="Read only"><p className="small muted">Only operations managers and administrators can publish policy versions.</p></Card>}
      </div>
      {older.length > 0 && (
        <Card flush title="Version history" className="section">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Version</th><th>Published</th><th>Incident P1–P4 (h)</th><th>Case P1–P4 (h)</th><th>Note</th></tr></thead>
            <tbody>{older.map((p: any) => <tr key={p.id}><td><Badge tone="neutral">v{p.version} · superseded</Badge></td><td className="small">{fmtDate(p.created_at, true)}<span className="cell-sub">{p.created_by ?? "seeded"}</span></td>
              <td className="mono small">{PRI.map((x) => p.targets.incident?.[x]).join(" / ")}</td><td className="mono small">{PRI.map((x) => p.targets.case?.[x]).join(" / ")}</td><td className="small">{p.note ?? "—"}</td></tr>)}</tbody>
          </table></div>
        </Card>
      )}
    </>
  );
}
