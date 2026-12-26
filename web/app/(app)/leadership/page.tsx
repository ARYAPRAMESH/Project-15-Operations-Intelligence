import Link from "next/link";
import { load } from "../../_lib/api";
import { Badge, Card, Empty, Icon, Kpi, PageHeader, fmtDate, fmtPct } from "../../_components/ui";

export const metadata = { title: "Leadership centre" };

const KIND = {
  fact: <Badge tone="info">Measured fact</Badge>,
  plan: <Badge tone="violet">Planning assumption</Badge>,
  decision: <Badge tone="ok">Human decision</Badge>,
};

function Withheld({ res, what }: { res: any; what: string }) {
  const forbidden = res?.error?.code === "FORBIDDEN";
  return <p className="small muted" style={{ margin: 0 }}><Icon name="shield" size={14} /> {forbidden ? `${what} is not available to your role.` : res?.error?.message ?? `${what} could not be loaded.`}</p>;
}

export default async function LeadershipCentre() {
  const [sum, rev, scen, cov, dep] = await Promise.all([
    load("/api/v1/portfolio/summary"), load("/api/v1/leadership/reviews"), load("/api/v1/leadership/scenarios"),
    load("/api/v1/workforce/coverage"), load("/api/v1/workforce/dependencies"),
  ]);
  const t = sum.ok ? sum.data.totals : null;
  const reviews: any[] = rev.ok ? rev.data.items : [];
  const approved = reviews.filter((r) => r.state === "approved");
  const drafts = reviews.filter((r) => r.state === "draft");
  const deps: any[] = dep.ok ? dep.data.items : [];
  const riskCount = (k: string) => deps.filter((d) => d.risk === k).length;
  return (
    <>
      <PageHeader eyebrow="Leadership and planning" title="Leadership centre">
        One view across the portfolio, its reviews, staffing scenarios and workforce coverage. Each panel says what kind of information it is and links to the evidence behind it.
      </PageHeader>
      <div className="pill-row section" aria-label="Information types">
        {KIND.fact}<span className="small muted">measured from source evidence at a stated cut-off</span>
        {KIND.plan}<span className="small muted">hypothetical; never changes staffing or tickets</span>
        {KIND.decision}<span className="small muted">recorded by an accountable person</span>
      </div>

      <section className="section" aria-labelledby="portfolio-h">
        <div className="section-head"><h2 id="portfolio-h" className="h3">Portfolio at the latest cut-off</h2>{KIND.fact}
          {sum.ok && <Link className="btn btn-ghost btn-sm" href="/portfolio">Executive dashboard</Link>}</div>
        {!sum.ok ? <Card><Withheld res={sum} what="The portfolio summary" /></Card> : (
          <>
            <p className="small muted" style={{ margin: "0 0 .6rem" }}>Cut-off {fmtDate(sum.data.cutoff, true)} · {sum.data.window_days}-day window · data {sum.data.freshness.status}
              {sum.data.scope === "restricted" && " · restricted to your offerings"}</p>
            <div className="grid g4">
              <Kpi label="Opened" value={t.opened} icon="inbox" foot={`Baseline ${t.baseline_opened}`} />
              <Kpi label="Backlog" value={t.backlog} icon="layers" tone="amber" foot={`${t.aged_backlog} aged`} />
              <Kpi label="SLA compliance" value={t.sla_compliance.value === null ? "—" : fmtPct(t.sla_compliance.value)} icon="check" tone="teal"
                foot={t.sla_compliance.value === null ? "Insufficient evidence" : `${t.sla_compliance.numerator}/${t.sla_compliance.denominator} measured`} />
              <Kpi label="Signals raised" value={sum.data.signals.length} icon="flag" tone="rose" foot={<Link href="/portfolio/signals">Review signals</Link>} />
            </div>
          </>
        )}
      </section>

      <div className="grid g-main section">
        <Card title="Operating reviews" sub="Frozen scope, cut-off and scorecard; approval is a human decision"
          action={rev.ok ? <Link className="btn btn-ghost btn-sm" href="/leadership/reviews">All reviews</Link> : undefined}>
          {!rev.ok ? <Withheld res={rev} what="Operating reviews" /> : reviews.length === 0 ? <Empty title="No reviews you can see" icon="file" /> : (
            <ul className="list">
              {approved.slice(0, 2).map((r) => (
                <li key={r.id}><span className="small"><Link href={`/leadership/reviews/${r.id}`}><b>{r.title}</b></Link>
                  <span className="cell-sub">Cut-off {fmtDate(r.cutoff, true)} · approved by {r.approved_by} on {fmtDate(r.approved_at)}</span></span>{KIND.decision}</li>
              ))}
              <li><span className="small">{drafts.length} prepared {drafts.length === 1 ? "review awaits" : "reviews await"} approval</span>{drafts.length > 0 && <Badge tone="warn">pending</Badge>}</li>
            </ul>
          )}
        </Card>
        <Card title="Staffing scenarios" sub="Explorations against roster evidence, not committed plans"
          action={scen.ok ? <Link className="btn btn-ghost btn-sm" href="/leadership/scenarios">All scenarios</Link> : undefined}>
          {!scen.ok ? <Withheld res={scen} what="Scenario planning (organization-wide access)" /> : scen.data.items.length === 0 ? <Empty title="No scenarios yet" icon="layers" /> : (
            <ul className="list">{scen.data.items.slice(0, 3).map((s: any) => (
              <li key={s.id}><span className="small"><Link href={`/leadership/scenarios/${s.id}`}><b>{s.title}</b></Link>
                <span className="cell-sub">{s.versions} version{s.versions === 1 ? "" : "s"} · unserved windows {s.baseline?.gap ?? "—"} at baseline → {s.latest?.gap ?? "—"} in the latest version</span></span>{KIND.plan}</li>
            ))}</ul>
          )}
        </Card>
      </div>

      <div className="grid g-main section">
        <Card title="Workforce coverage" sub="Shifts by offering; unknown means no roster evidence, not covered"
          action={cov.ok ? <Link className="btn btn-ghost btn-sm" href="/workforce">Coverage</Link> : undefined}>
          {!cov.ok ? <Withheld res={cov} what="Workforce coverage" /> : (
            <div className="table-wrap"><table className="data"><thead><tr><th>Offering</th><th className="num">Shifts</th><th className="num">With a gap</th><th className="num">Unknown</th></tr></thead>
              <tbody>{cov.data.summary.map((s: any) => (
                <tr key={s.offering_key}><th scope="row">{s.offering}</th><td className="num">{s.shifts}</td>
                  <td className="num">{s.gap ? <Badge tone="bad">{s.gap}</Badge> : 0}</td><td className="num">{s.unknown ? <Badge tone="warn">{s.unknown}</Badge> : 0}</td></tr>
              ))}</tbody></table></div>
          )}
        </Card>
        <Card title="Specialist dependency" sub="How many people hold each offering's specialist skill; never a performance measure"
          action={dep.ok ? <Link className="btn btn-ghost btn-sm" href="/workforce/skills">Skills and dependencies</Link> : undefined}>
          {!dep.ok ? <Withheld res={dep} what="Specialist dependency" /> : (
            <ul className="list">
              <li><span className="small">Single point of dependency</span><Badge tone={riskCount("critical") ? "bad" : "ok"}>{riskCount("critical")}</Badge></li>
              <li><span className="small">Thin cover (two people)</span><Badge tone={riskCount("elevated") ? "warn" : "ok"}>{riskCount("elevated")}</Badge></li>
              {riskCount("below_min_group") > 0 && <li><span className="small">Small group, detail withheld</span><Badge tone="warn">{riskCount("below_min_group")}</Badge></li>}
              <li><span className="small">Resilient</span><Badge tone="ok">{riskCount("resilient")}</Badge></li>
              <li><span className="small muted">As of {fmtDate(dep.data.as_of, true)}{dep.data.level === "aggregate" ? ` · groups below ${dep.data.min_group} withheld` : ""}</span></li>
            </ul>
          )}
        </Card>
      </div>
      <p className="small muted section">Workforce figures come from one synthetic roster week and are not evidence of long-term capacity. Scenario results are hypothetical. No individual is scored, ranked or allocated.</p>
    </>
  );
}
