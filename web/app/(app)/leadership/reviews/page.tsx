import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { Badge, Card, Empty, Flash, Kpi, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Operating reviews" };

async function prepare(f: FormData) {
  "use server";
  const scope = f.getAll("scope").map(String);
  const r = await api<any>("/api/v1/leadership/reviews", { json: { cadence: f.get("cadence"), title: f.get("title") || undefined,
    scope: scope.length ? scope : ["all"], scenario_version_ids: f.getAll("scenario").map(String) } });
  if (r.ok) redirect(`/leadership/reviews/${r.data.id}?ok=${encodeURIComponent("Review prepared; scope, cut-off and scorecard are frozen.")}`);
  redirect(flash("/leadership/reviews", r, ""));
}

export default async function Reviews({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const res = await load("/api/v1/leadership/reviews");
  if (!res.ok) return <><PageHeader eyebrow="Leadership and planning" title="Operating reviews" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <PageHeader eyebrow="Leadership and planning" title="Operating reviews">
        Daily, weekly and monthly portfolio reviews. Preparing a review freezes its scope, data cut-off and scorecard. Leadership approves and exports it.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="grid g4 section">
        <Kpi label="Reviews" value={d.items.length} icon="file" foot="All cadences" />
        <Kpi label="Awaiting approval" value={d.items.filter((r: any) => r.state === "draft").length} icon="clock" tone="amber" foot="Prepared, not approved" />
        <Kpi label="Approved" value={d.items.filter((r: any) => r.state === "approved").length} icon="check" tone="teal" foot="Immutable" />
        <Kpi label="Exports" value={d.items.reduce((a: number, r: any) => a + r.exports, 0)} icon="download" tone="violet" foot="CSV, re-authorized at download" />
      </div>
      <div className="grid g-main">
        <Card flush title="Review history">
          {d.items.length === 0 ? <Empty title="No reviews yet" icon="file" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Review</th><th>Cadence</th><th>Cut-off</th><th>State</th><th>Approved by</th></tr></thead>
              <tbody>{d.items.map((r: any) => (
                <tr key={r.id}><th scope="row"><Link href={`/leadership/reviews/${r.id}`}>{r.title}</Link><span className="cell-sub">Scope: {r.scope.join(", ")} · prepared by {r.created_by}</span></th>
                  <td>{r.cadence} <span className="cell-sub">{r.window_days}-day window</span></td><td className="small nowrap">{fmtDate(r.cutoff, true)}</td>
                  <td><Badge tone={r.state === "approved" ? "ok" : "warn"}>{r.state}</Badge>{r.exports > 0 && <span className="cell-sub">{r.exports} export{r.exports > 1 ? "s" : ""}</span>}</td>
                  <td className="small">{r.approved_by ?? "—"}<span className="cell-sub">{r.approved_at ? fmtDate(r.approved_at, true) : ""}</span></td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        {d.can_prepare ? (
          <Card title="Prepare a review" sub={`Data cut-off ${fmtDate(d.default_cutoff, true)}`}>
            <form action={prepare} className="form">
              <label className="field">Cadence<select name="cadence" defaultValue="weekly"><option value="daily">Daily (1-day window)</option><option value="weekly">Weekly (7-day window)</option><option value="monthly">Monthly (28-day window)</option></select></label>
              <label className="field">Title <span className="hint">Optional</span><input name="title" maxLength={160} /></label>
              <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Scope (none ticked = all offerings)</legend>
                {d.offerings.map((o: any) => <label key={o.key} className="choice"><input type="checkbox" name="scope" value={o.key} /> {o.name}</label>)}</fieldset>
              {d.scenario_versions.length > 0 && <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Attach scenarios</legend>
                {d.scenario_versions.map((v: any) => <label key={v.id} className="choice"><input type="checkbox" name="scenario" value={v.id} /> {v.title} · v{v.version}</label>)}</fieldset>}
              <button className="btn btn-primary" type="submit">Prepare and freeze</button>
            </form>
          </Card>
        ) : <Card title="Preparation"><p className="small muted" style={{ margin: 0 }}>Operations managers prepare reviews. {d.can_approve ? "You approve and export them." : ""}</p></Card>}
      </div>
    </>
  );
}
