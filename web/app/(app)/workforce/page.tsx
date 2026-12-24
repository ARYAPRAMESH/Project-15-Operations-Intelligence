import Link from "next/link";
import { load, qs } from "../../_lib/api";
import { Badge, Card, Empty, Icon, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Workforce coverage" };
const TONE: Record<string, string> = { covered: "#0f9d8a", gap: "#e11d48", unknown: "#cbd5e1" };
const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short", timeZone: "UTC" });

export default async function Coverage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const res = await load(`/api/v1/workforce/coverage${qs({ offering: sp.offering })}`);
  if (!res.ok) return <><PageHeader eyebrow="Workforce intelligence" title="Coverage by shift" /><Unavailable error={res.error} /></>;
  const d = res.data;
  const tot = d.summary.reduce((a: any, s: any) => ({ shifts: a.shifts + s.shifts, gap: a.gap + s.gap, unknown: a.unknown + s.unknown, covered: a.covered + s.covered }), { shifts: 0, gap: 0, unknown: 0, covered: 0 });
  const header = (
    <PageHeader eyebrow="Workforce intelligence" title="Coverage by shift" actions={<a className="btn" href="/workforce/export">Export CSV</a>}>
      Required specialist cover against rostered people holding a skill that is valid for the whole shift. Shifts without roster evidence are <b>unknown</b>, never guessed.
      Nobody is scored or ranked, and nothing is allocated automatically.
    </PageHeader>
  );
  const kpis = (
    <div className="grid g4 section">
      <Kpi label="Shifts in view" value={tot.shifts} icon="calendar" foot={`${d.summary.length} offerings`} />
      <Kpi label="Covered" value={tot.covered} icon="check" tone="teal" foot="Required cover met" />
      <Kpi label="Gaps" value={tot.gap} icon="alert" tone="rose" foot="Required exceeds valid available" />
      <Kpi label="Unknown" value={tot.unknown} icon="info" tone="amber" foot="No roster evidence" />
    </div>
  );
  const sources = (
    <Card title="Evidence" sub="Synthetic workforce sources and when they were loaded">
      <ul className="list">{d.sources.map((s: any) => (
        <li key={s.filename} style={{ flexWrap: "wrap", gap: ".4rem" }}><span className="small" style={{ minWidth: 0, overflowWrap: "anywhere" }}><span className="mono">{s.filename}</span><span className="cell-sub">{s.kind} · {s.row_count} rows · loaded {fmtDate(s.loaded_at, true)}</span></span>
          <Badge tone={s.provenance === "supplied_fixture" ? "info" : "violet"}>{s.provenance === "supplied_fixture" ? "supplied fixture" : "supplementary"}</Badge></li>))}</ul>
    </Card>
  );
  if (d.level === "aggregate") {
    return (
      <>{header}
        <div className="alert alert-info section"><Icon name="shield" /><div>You are viewing <b>approved aggregates</b>. Named staffing detail is not available to your role.</div></div>
        {kpis}
        <div className="grid g-main">
          <Card flush title="Daily coverage by offering">
            <div className="table-wrap"><table className="data"><thead><tr><th>Day</th><th>Offering</th><th className="num">Shifts</th><th className="num">With a gap</th><th className="num">Unknown</th></tr></thead>
              <tbody>{d.daily.map((r: any) => <tr key={r.day + r.offering}><td className="nowrap">{day(r.day + "T00:00:00Z")}</td><td>{r.offering}</td><td className="num">{r.shifts}</td>
                <td className="num">{r.gap ? <Badge tone="bad">{r.gap}</Badge> : 0}</td><td className="num">{r.unknown ? <Badge tone="warn">{r.unknown}</Badge> : 0}</td></tr>)}</tbody></table></div>
          </Card>
          {sources}
        </div>
      </>
    );
  }
  const offerings: string[] = Array.from(new Set(d.shifts.map((s: any) => s.offering)));
  const slots: string[] = Array.from(new Set(d.shifts.map((s: any) => s.start))).sort() as string[];
  return (
    <>{header}{kpis}
      <Card title="Coverage heatmap" sub="Each cell is one shift: valid available / required" className="section">
        {d.shifts.length === 0 ? <Empty title="No shifts in scope" icon="calendar" /> : (
          <div className="table-wrap">
            <table className="data heat" aria-label="Coverage heatmap">
              <thead><tr><th>Offering</th>{slots.map((t) => <th key={t} className="small" style={{ textAlign: "center" }}>{day(t)}<span className="cell-sub">{t.slice(11, 16)}</span></th>)}</tr></thead>
              <tbody>{offerings.map((o) => (
                <tr key={o}><th scope="row" className="nowrap">{o}</th>{slots.map((t) => {
                  const s = d.shifts.find((x: any) => x.offering === o && x.start === t);
                  if (!s) return <td key={t} />;
                  return <td key={t} style={{ textAlign: "center", padding: ".3rem" }}>
                    <span title={`${s.skill}: ${s.status}${s.reason ? " — " + s.reason : ""}`} style={{ display: "inline-block", minWidth: 40, padding: ".25rem .35rem", borderRadius: 6,
                      background: TONE[s.status], color: s.status === "unknown" ? "#334155" : "#fff", fontWeight: 600, fontSize: ".78rem" }}>
                      {s.status === "unknown" ? "?" : `${s.available}/${s.required}`}</span></td>;
                })}</tr>
              ))}</tbody>
            </table>
          </div>
        )}
        <div className="legend" style={{ marginTop: ".6rem" }}><span><i style={{ background: TONE.covered }} />Covered</span><span><i style={{ background: TONE.gap }} />Gap</span><span><i style={{ background: TONE.unknown }} />Unknown — no roster</span></div>
      </Card>
      <div className="grid g-main">
        <Card flush title="Gaps and unknown shifts" sub="With the evidence behind each">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Shift</th><th>Offering · skill</th><th className="num">Required</th><th className="num">Available</th><th>Rostered</th></tr></thead>
            <tbody>{d.shifts.filter((s: any) => s.status !== "covered").map((s: any) => (
              <tr key={s.id}><td className="nowrap small">{day(s.start)} {s.start.slice(11, 16)}–{s.end.slice(11, 16)}<span className="cell-sub">{s.provenance === "supplied_fixture" ? "supplied fixture" : "supplementary"}</span></td>
                <td>{s.offering}<span className="cell-sub">{s.skill}</span></td><td className="num">{s.required}</td>
                <td className="num">{s.status === "unknown" ? <Badge tone="warn">unknown</Badge> : <Badge tone="bad">{s.available}</Badge>}</td>
                <td className="small">{s.status === "unknown" ? s.reason : s.staff.map((p: any, i: number) => <div key={i}>{p.name ?? "Rostered person"}{p.excluded_reason ? <span className="muted"> — not counted: {p.excluded_reason}</span> : ""}</div>)}</td></tr>
            ))}</tbody></table></div>
        </Card>
        <div className="stack">
          <Card title="By offering">
            <ul className="list">{d.summary.map((s: any) => (
              <li key={s.offering_key} style={{ display: "grid", gridTemplateColumns: "1fr 110px", gap: ".6rem", alignItems: "center" }}>
                <Link href={`/workforce${qs({ offering: s.offering_key })}`} className="small">{s.offering}<span className="cell-sub">{s.covered} covered · {s.gap} gap · {s.unknown} unknown</span></Link>
                <div style={{ display: "flex", height: 10, borderRadius: 999, overflow: "hidden", background: "#eef2f6" }}>
                  {(["covered", "gap", "unknown"] as const).map((k) => s[k] > 0 && <span key={k} style={{ width: `${(100 * s[k]) / s.shifts}%`, background: TONE[k] }} />)}</div></li>
            ))}</ul>
          </Card>
          {sources}
        </div>
      </div>
    </>
  );
}
