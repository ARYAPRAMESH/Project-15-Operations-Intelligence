import Link from "next/link";
import { load, qs } from "../../../_lib/api";
import { Donut, LineChart, StackedBar } from "../../../_components/charts";
import { CutoffForm, Delta, Freshness, PolicyChip, PriorityMeters, RatioValue, SIGNAL_ICON, SIGNAL_LABEL, asOfLine, complianceTone, cutoffParam, reasonText, signalText } from "../../../_components/measures";
import { Badge, Card, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtHours, fmtNum, fmtPct } from "../../../_components/ui";

export const metadata = { title: "Offering health" };

export default async function OfferingHealth({ params, searchParams }: { params: Promise<{ key: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { key } = await params;
  const sp = await searchParams;
  const window = Number(sp.window ?? 28);
  const res = await load(`/api/v1/portfolio/offerings/${key}/metrics${qs({ cutoff: cutoffParam(sp.date), window: String(window) })}`);
  if (!res.ok) return <><PageHeader eyebrow="Portfolio intelligence" title="Offering health" /><Unavailable error={res.error} /></>;
  const d = res.data, c = d.current, b = d.baseline;
  const ev = (measure: string) => `/portfolio/evidence/${d.snapshot_id}?measure=${measure}`;
  const labels = d.trend.map((p: any) => fmtDate(p.week_ending).slice(0, 6));
  const excluded = Object.entries(c.sla_compliance.excluded as Record<string, number>);
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href={`/portfolio${qs({ date: sp.date, window: sp.window })}`}>Executive dashboard</Link> / {d.offering.name}</nav>
      <PageHeader eyebrow="Offering health" title={d.offering.name} actions={<CutoffForm action={`/portfolio/${key}`} cutoff={d.cutoff} window={window} />}>
        {asOfLine(d.cutoff, d.window_days)} · {d.coverage.records_as_of_cutoff} records known at the cut-off · <Link href={`/services/${key}`}>ownership and resolvers</Link>
      </PageHeader>
      <div className="pill-row section"><Freshness f={d.freshness} /><PolicyChip p={d.policy} /><Badge tone="neutral">Snapshot {String(d.snapshot_id).slice(0, 8)}</Badge></div>
      <div className="grid g4 section">
        <Kpi label="Opened" value={<Link href={ev("opened")}>{fmtNum(c.opened)}</Link>} icon="trend" foot={<Delta cur={c.opened} base={b.opened} goodWhenUp={false} />} />
        <Kpi label="Closed" value={<Link href={ev("closed")}>{fmtNum(c.closed)}</Link>} icon="check" tone="teal" foot={<Delta cur={c.closed} base={b.closed} />} />
        <Kpi label="Open backlog" value={<Link href={ev("backlog")}>{fmtNum(c.backlog)}</Link>} icon="inbox" tone="violet" foot={<><Link href={ev("aged_backlog")}>{c.aged_backlog} aged</Link> · <Link href={ev("open_breached")}>{c.open_breached} past target</Link>{c.open_clock_unavailable ? ` · ${c.open_clock_unavailable} clock unavailable` : ""}</>} />
        <Kpi label="Median resolution" value={c.median_resolution_hours.value === null ? <RatioValue ratio={c.median_resolution_hours} /> : fmtHours(c.median_resolution_hours.value)} icon="clock" tone="amber"
          foot={b.median_resolution_hours.value !== null ? `Prior window ${fmtHours(b.median_resolution_hours.value)}` : "No comparable baseline"} />
      </div>
      <div className="grid g-main top section">
        <Card title="Weekly trend" sub="Opened, closed and SLA compliance — each week computed from its own as-of state">
          <LineChart label={`${d.offering.name} weekly opened and closed`} labels={labels}
            series={[{ name: "Opened", values: d.trend.map((p: any) => p.opened), color: "#2563eb" }, { name: "Closed", values: d.trend.map((p: any) => p.closed), color: "#0f9d8a" }]} />
          <div className="divider" />
          <LineChart label={`${d.offering.name} weekly SLA compliance`} labels={labels} height={170} yMax={1} yFormat={(v) => `${Math.round(v * 100)}%`}
            series={[{ name: "SLA compliance (weeks with ≥ minimum sample)", values: d.trend.map((p: any) => (p.sla_compliance === null ? null : p.sla_compliance)), color: "#7c3aed" }]} />
        </Card>
        <div className="stack">
          <Card title="SLA compliance" sub="Pause-adjusted clock vs synthetic targets">
            <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
              <Donut label="SLA compliance" value={c.sla_compliance.numerator} total={c.sla_compliance.value === null ? null : c.sla_compliance.denominator} color={complianceTone(c.sla_compliance.value)} />
              <div className="small">
                <div><Link href={ev("sla_met")}>{c.sla_compliance.numerator} met</Link> · <Link href={ev("sla_breached")}>{c.sla_compliance.breached} breached</Link></div>
                <div className="muted"><Delta cur={c.sla_compliance.value} base={b.sla_compliance.value} pct /></div>
                {excluded.length > 0 && <div style={{ marginTop: ".4rem" }}><Link href={ev("sla_excluded")}>{excluded.reduce((a, [, n]) => a + n, 0)} excluded</Link>: {excluded.map(([r, n]) => `${n} ${reasonText(r).toLowerCase()}`).join(", ")}</div>}
                {c.sla_compliance.value === null && <div className="muted" style={{ marginTop: ".4rem" }}>{reasonText(c.sla_compliance.reason)} ({c.sla_compliance.denominator} measured, minimum {d.policy.rules.min_denominator}).</div>}
              </div>
            </div>
            <div className="divider" />
            <div className="small muted" style={{ marginBottom: ".4rem" }}>By priority (met / measured)</div>
            <PriorityMeters byPriority={c.sla_by_priority} />
          </Card>
          <Card title="Backlog age">
            <StackedBar label="Backlog by age" segments={c.aging.map((a: any, i: number) => ({ label: a.bucket, value: a.count, color: ["#0f9d8a", "#2563eb", "#7c3aed", "#d97706", "#e11d48"][i] }))} />
          </Card>
          <Card title="Handoffs" sub="Closed items reassigned at least once">
            <div className="kpi" style={{ padding: 0, border: 0, boxShadow: "none" }}><div className="value"><RatioValue ratio={c.reassignment_rate} digits={1} /></div></div>
            <p className="small muted">{c.reassignment_rate.value !== null ? <><Link href={ev("reassigned")}>{c.reassignment_rate.numerator} reassigned</Link> of {c.reassignment_rate.denominator} with event coverage{c.reassignment_rate.uncovered ? `; ${c.reassignment_rate.uncovered} without coverage excluded` : ""}.</> : "Requires assignment-event coverage for the items' whole lifetime."}</p>
          </Card>
        </div>
      </div>
      <Card title="Rule evaluation" sub={`Signals rules ${d.policy.rules ? "from policy v" + d.policy.version : ""} — raised, suppressed for low sample, or unavailable`} className="section">
        <ul className="list">{d.signals.map((x: any) => (
          <li key={x.kind}><span style={{ display: "flex", gap: ".6rem", alignItems: "center" }}><Icon name={SIGNAL_ICON[x.kind]} size={16} /><span><b>{SIGNAL_LABEL[x.kind] ?? x.kind.replace(/_/g, " ")}</b><span className="cell-sub">{signalText(x)}</span></span></span>
            <Badge tone={x.status === "raised" ? (x.severity === "high" ? "bad" : "warn") : "neutral"}>{x.status === "raised" ? `raised · ${x.severity}` : x.status.replace(/_/g, " ")}</Badge></li>
        ))}</ul>
        {d.signals.every((x: any) => x.status !== "raised") && <p className="small muted">No rule exceeded its threshold for this offering.</p>}
      </Card>
      <p className="small muted section">Compliance {fmtPct(c.sla_compliance.value)} is pooled over items closed in the window; open items past target are counted separately so that backlog risk is not hidden.</p>
    </>
  );
}
