import Link from "next/link";
import { load } from "../../../_lib/api";
import { BarChart } from "../../../_components/charts";
import { Freshness, RatioValue, complianceTone, signalText } from "../../../_components/measures";
import { Badge, Card, Flash, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../../_components/ui";

export const metadata = { title: "Review brief" };

export default async function Brief({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/review-briefs/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Review brief" title="Brief" /><Unavailable error={res.error} /></>;
  const b = res.data, c = b.content, t = c.totals;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/briefs">Review briefs</Link> / {b.title}</nav>
      <PageHeader eyebrow="Stored review brief · read only" title={b.title}
        actions={<><Badge tone="synthetic">Policy v{b.policy_version}</Badge> <Badge tone="neutral">{b.metric_set_version}</Badge></>}>
        {c.window_days}-day window ending {fmtDate(b.cutoff, true)} · saved by {b.created_by ?? "—"} on {fmtDate(b.created_at, true)}. Figures are frozen at save time.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="pill-row section"><Freshness f={c.freshness} /><Badge tone="neutral">{c.scope === "organization" ? "Organization-wide" : "Restricted scope"}</Badge></div>
      <div className="grid g4 section">
        <Kpi label="Opened" value={fmtNum(t.opened)} icon="trend" foot={`Prior window ${fmtNum(t.baseline_opened)}`} />
        <Kpi label="SLA compliance" value={<RatioValue ratio={t.sla_compliance} digits={1} />} icon="target" tone="teal" foot={`${t.sla_compliance.numerator}/${t.sla_compliance.denominator} measured`} />
        <Kpi label="Open backlog" value={fmtNum(t.backlog)} icon="inbox" tone="violet" foot={`${t.open_breached} past target`} />
        <Kpi label="Signals raised" value={c.signals.length} icon="flag" tone="amber" foot="Rule-based, not diagnoses" />
      </div>
      <div className="grid g2">
        <Card title="SLA compliance by offering">
          <BarChart label="SLA compliance by offering in the brief" height={190} format={(v) => `${Math.round(v * 100)}%`}
            data={c.offerings.map((o: any) => ({ label: o.offering.name, value: o.current.sla_compliance.value, color: complianceTone(o.current.sla_compliance.value) }))} />
        </Card>
        <Card title="Signals at the time">
          <ul className="list">{c.signals.map((x: any) => <li key={`${x.offering.key}-${x.kind}`}><span><b>{x.offering.name}</b> · {x.label}<span className="cell-sub">{signalText(x)}</span></span><Badge tone={x.severity === "high" ? "bad" : "warn"}>{x.severity}</Badge></li>)}</ul>
        </Card>
      </div>
    </>
  );
}
