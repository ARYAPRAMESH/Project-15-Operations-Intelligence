import Link from "next/link";
import { load, qs } from "../../../_lib/api";
import { CutoffForm, PolicyChip, SIGNAL_ICON, asOfLine, cutoffParam, signalText } from "../../../_components/measures";
import { Badge, Card, Empty, Icon, PageHeader, Unavailable } from "../../../_components/ui";

export const metadata = { title: "Signals" };

export default async function Signals({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const window = Number(sp.window ?? 28);
  const res = await load(`/api/v1/portfolio/signals${qs({ cutoff: cutoffParam(sp.date), window: String(window) })}`);
  if (!res.ok) return <><PageHeader eyebrow="Portfolio intelligence" title="Signals" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/portfolio">Executive dashboard</Link> / Signals</nav>
      <PageHeader eyebrow="Portfolio intelligence" title="Signals" actions={<CutoffForm action="/portfolio/signals" cutoff={sp.date ? d.cutoff : undefined} window={window} />}>
        Rule-based anomaly indicators ({d.rule_version}), {asOfLine(d.cutoff, d.window_days)}. Signals are not diagnoses: they point to where to look, with the figures that triggered them.
      </PageHeader>
      <div className="pill-row section"><PolicyChip p={d.policy} /><Badge tone="neutral">Minimum sample {d.policy.rules.min_denominator}</Badge></div>
      <Card flush title={`${d.raised.length} raised`} sub="Ordered by severity, then offering">
        {d.raised.length === 0 ? <Empty title="No signals raised" icon="check" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th className="num">#</th><th>Offering</th><th>Signal</th><th>Evidence</th><th>Severity</th></tr></thead>
            <tbody>{d.raised.map((x: any) => (
              <tr key={`${x.offering.key}-${x.kind}`}>
                <td className="num">{x.ordinal}</td>
                <th scope="row"><Link href={`/portfolio/${x.offering.key}${qs({ date: sp.date, window: sp.window })}`}>{x.offering.name}</Link></th>
                <td><span style={{ display: "inline-flex", gap: ".4rem", alignItems: "center" }}><Icon name={SIGNAL_ICON[x.kind]} size={15} />{x.label}</span></td>
                <td className="small">{signalText(x)}</td>
                <td><Badge tone={x.severity === "high" ? "bad" : "warn"}>{x.severity}</Badge></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
      <Card flush title={`${d.not_evaluated.length} not raised for data reasons`} sub="Suppressed below the minimum sample, or unavailable without event coverage — shown so that silence is not mistaken for health" className="section">
        {d.not_evaluated.length === 0 ? <Empty title="Every rule could be evaluated" icon="check" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Offering</th><th>Rule</th><th>Status</th><th>Why</th></tr></thead>
            <tbody>{d.not_evaluated.map((x: any) => (
              <tr key={`${x.offering.key}-${x.kind}`}><th scope="row">{x.offering.name}</th><td>{x.label}</td><td><Badge tone="neutral">{x.status.replace(/_/g, " ")}</Badge></td><td className="small">{signalText(x)}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  );
}
