import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load, qs } from "../../../../_lib/api";
import { ScenarioFields, scenarioInputs } from "../../../../_components/scenario";
import { Badge, Card, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate } from "../../../../_components/ui";

export const metadata = { title: "Scenario comparison" };

async function addVersion(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api<any>(`/api/v1/leadership/scenarios/${id}/versions`, { json: { inputs: scenarioInputs(f), assumption_source: f.get("assumption_source") } });
  redirect(r.ok ? `/leadership/scenarios/${id}?b=${r.data.version}&ok=${encodeURIComponent(`Version ${r.data.version} calculated.`)}` : flash(`/leadership/scenarios/${id}`, r, ""));
}

const dt = (v: string) => new Date(v).toLocaleString("en-GB", { weekday: "short", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

export default async function Scenario({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const sp = await searchParams;
  const [res, meta] = await Promise.all([load(`/api/v1/leadership/scenarios/${id}/comparison${qs({ a: sp.a, b: sp.b })}`), load("/api/v1/leadership/scenarios")]);
  if (!res.ok) return <><PageHeader eyebrow="Leadership and planning" title="Scenario" /><Unavailable error={res.error} /></>;
  const { scenario: s, versions, left: L, right: R, delta } = res.data;
  const counts = R.uncovered_windows.every((w: any) => w.available !== undefined);
  const rows = R.offerings.map((o: any) => ({ o, l: L.offerings.find((x: any) => x.offering_key === o.offering_key) }));
  const bar = (v: number, max: number, color: string) => <div className="progress" style={{ height: 10 }}><span style={{ width: `${max ? (100 * v) / max : 0}%`, background: color }} /></div>;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/leadership/scenarios">Scenarios</Link> / {s.title}</nav>
      <PageHeader eyebrow="Staffing scenario · exploration" title={s.title} actions={<Badge tone="violet">Hypothetical schedule</Badge>}>
        By {s.created_by} · {fmtDate(s.created_at, true)} · comparing <b>{L.label}</b> with <b>{R.label}</b>
      </PageHeader>
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="alert alert-info section"><Icon name="info" /><div>{R.limitations[0]}</div></div>
      <div className="grid g4 section">
        <Kpi label="Covered shifts" value={R.totals.covered} icon="check" tone="teal" foot={`${delta.covered >= 0 ? "+" : ""}${delta.covered} vs ${L.label.split(" (")[0].toLowerCase()}`} />
        <Kpi label="Unserved windows" value={R.totals.gap} icon="alert" tone="rose" foot={`${delta.gap >= 0 ? "+" : ""}${delta.gap} vs ${L.label.split(" (")[0].toLowerCase()}`} />
        <Kpi label="Unknown (no roster)" value={R.totals.unknown} icon="info" tone="amber" foot="Excluded, not assumed covered" />
        <Kpi label="Shifts considered" value={R.totals.shifts} icon="calendar" foot={`Evidence ${R.evidence.method}`} />
      </div>
      <div className="grid g-main section">
        <Card title="Coverage: before and after" sub="Covered shifts per offering — grey is the comparison basis, colour is this version">
          <ul className="list">{rows.map(({ o, l }: any) => (
            <li key={o.offering_key} style={{ display: "grid", gridTemplateColumns: "150px 1fr 70px", gap: ".6rem", alignItems: "center" }}>
              <span className="small"><b>{o.offering}</b><span className="cell-sub">{o.gap} unserved · {o.unknown} unknown</span></span>
              <div style={{ display: "grid", gap: 4 }}>{bar(l?.covered ?? 0, o.shifts, "#94a3b8")}{bar(o.covered, o.shifts, o.gap > (l?.gap ?? 0) ? "#e11d48" : "#0f9d8a")}</div>
              <span className="small right">{l?.covered ?? "—"} → <b>{o.covered}</b></span></li>
          ))}</ul>
        </Card>
        <Card title="Demand per covered hour" sub="With ±10% demand sensitivity">
          <ul className="list">{R.offerings.map((o: any) => (
            <li key={o.offering_key}><span className="small">{o.offering}<span className="cell-sub">{o.demand_items} items · {o.covered_hours} covered hours</span></span>
              <span className="small nowrap"><b>{o.items_per_covered_hour ?? "—"}</b> <span className="muted">({o.sensitivity.demand_minus_10 ?? "—"}–{o.sensitivity.demand_plus_10 ?? "—"})</span></span></li>))}</ul>
        </Card>
      </div>
      <div className="grid g-main">
        <div className="stack">
          <Card flush title="Unserved windows" sub="Shifts where valid available is below required in this version">
            {R.uncovered_windows.length === 0 ? <p className="small muted" style={{ padding: "0 1.2rem 1rem" }}>None — every rostered shift is covered.</p> : (
              <div className="table-wrap"><table className="data"><thead><tr><th>Shift</th><th>Offering · skill</th>{counts && <><th className="num">Required</th><th className="num">Available</th></>}</tr></thead>
                <tbody>{R.uncovered_windows.map((w: any, i: number) => <tr key={i}><td className="nowrap small">{dt(w.start)} – {w.end.slice(11, 16)}</td><td>{w.offering}<span className="cell-sub">{w.skill}</span></td>
                  {counts && <><td className="num">{w.required}</td><td className="num"><Badge tone="bad">{w.available}</Badge></td></>}</tr>)}</tbody></table>
                {!counts && <p className="small muted" style={{ padding: ".6rem 1.2rem 1rem", margin: 0 }}><Icon name="shield" size={14} /> Shift staffing counts are withheld at aggregate workforce access; the unserved windows themselves are shown.</p>}</div>
            )}
          </Card>
          <Card title="Versions and assumptions" sub="Each version is immutable and pins its inputs and evidence">
            <ol className="timeline">{versions.slice().reverse().map((v: any) => (
              <li key={v.version}><b>Version {v.version}</b> <Link className="small" href={`/leadership/scenarios/${id}?b=${v.version}`}>view vs baseline</Link>
                {v.version > 1 && <> · <Link className="small" href={`/leadership/scenarios/${id}?a=${v.version - 1}&b=${v.version}`}>vs v{v.version - 1}</Link></>}
                <div className="small muted">{v.author} · {fmtDate(v.created_at, true)} · source: {v.assumption_source}</div>
                <div className="small">{v.inputs.offering ? `Offering ${v.inputs.offering}. ` : ""}{(v.inputs.remove ?? []).map((r: any) => `Remove ${r.staff_ref} ${dt(r.start)}–${dt(r.end)}. `)}
                  {(v.inputs.availability_reduced ?? []).map((w: any) => `Specialist availability reduced ${dt(w.start)}–${dt(w.end)}. `)}
                  {(v.inputs.backup ?? []).map((b: any) => `Add ${b.count} backup. `)}{v.inputs.demand_multiplier && v.inputs.demand_multiplier !== 1 ? `Demand ×${v.inputs.demand_multiplier}.` : ""}</div></li>
            ))}</ol>
          </Card>
        </div>
        <div className="stack">
          <Card title="Limitations">{R.limitations.map((l: string, i: number) => <p key={i} className="small" style={{ margin: ".2rem 0" }}><Icon name="alert" size={14} /> {l}</p>)}</Card>
          {res.data.can_manage && meta.ok && (
            <Card title="Try another version" sub="Creates a new version; earlier versions never change">
              <form action={addVersion} className="form"><input type="hidden" name="id" value={id} />
                <ScenarioFields d={meta.data} defaults={versions[versions.length - 1].inputs} />
                <button className="btn btn-primary" type="submit">Calculate new version</button></form>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
