import Link from "next/link";
import { redirect } from "next/navigation";
import { api, can, flash, load, qs, session } from "../../_lib/api";
import { BarChart, LineChart, Sparkline, StackedBar } from "../../_components/charts";
import { CutoffForm, Delta, Freshness, PolicyChip, RatioValue, SIGNAL_ICON, asOfLine, complianceTone, cutoffParam, signalText } from "../../_components/measures";
import { Badge, Card, Empty, Flash, Icon, Kpi, PageHeader, SyntheticNotice, Unavailable, fmtDate, fmtHours, fmtNum, fmtPct } from "../../_components/ui";

export const metadata = { title: "Portfolio intelligence" };

async function saveBrief(formData: FormData) {
  "use server";
  const result = await api<{ id: string }>("/api/v1/review-briefs", { json: {
    title: formData.get("title") || undefined, cutoff: formData.get("cutoff") || undefined, window: Number(formData.get("window")),
  } });
  if (result.ok) redirect(`/briefs/${result.data.id}?ok=${encodeURIComponent("Review brief saved with its policy and cut-off pinned.")}`);
  redirect(flash("/portfolio", result, ""));
}

export default async function Portfolio({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const s = await session();
  const sp = await searchParams;
  const window = Number(sp.window ?? 28);
  const cutoff = cutoffParam(sp.date);
  const [sum, tr] = await Promise.all([load(`/api/v1/portfolio/summary${qs({ cutoff, window: String(window) })}`), load(`/api/v1/portfolio/trends${qs({ cutoff })}`)]);
  if (!sum.ok) return <><PageHeader eyebrow="Portfolio intelligence" title="Executive dashboard" /><Unavailable error={sum.error} /></>;
  const d = sum.data, t = d.totals;
  const points = tr.ok ? tr.data.points : [];
  const labels = points.map((p: any) => fmtDate(p.week_ending).slice(0, 6));
  const aging = d.offerings.reduce((acc: number[], o: any) => o.current.aging.map((a: any, i: number) => (acc[i] ?? 0) + a.count), [] as number[]);
  const AGE_COLORS = ["#0f9d8a", "#2563eb", "#7c3aed", "#d97706", "#e11d48"];
  return (
    <>
      <PageHeader eyebrow="Portfolio intelligence" title="Executive dashboard"
        actions={<CutoffForm action="/portfolio" cutoff={sp.date ? cutoff : d.cutoff} window={window} />}>
        Deterministic service measures for {d.scope === "organization" ? "every offering in the organization" : "the offerings you are assigned"} — {asOfLine(d.cutoff, d.window_days)}.
        Comparisons use the immediately preceding window under the same policy.
      </PageHeader>
      <div className="pill-row section"><Freshness f={d.freshness} /><PolicyChip p={d.policy} /><Badge tone="neutral">Definitions {d.definition_version}</Badge><Badge tone="neutral">Rules {d.rule_version}</Badge>
        {t.sla_excluded > 0 && <Badge tone="warn">{t.sla_excluded} closed items excluded from SLA</Badge>}</div>
      {d.freshness.status !== "fresh" && <div className="alert alert-warn section" role="status"><Icon name="alert" /><div><b>Source data is stale for this cut-off.</b> The latest source update was {fmtDate(d.freshness.latest_source_update, true)} — more than the policy's {d.freshness.threshold_hours} h freshness threshold. Measures reflect only what had been received.</div></div>}
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g4 section">
        <Kpi label="Demand (opened)" value={fmtNum(t.opened)} icon="trend" foot={<Delta cur={t.opened} base={t.baseline_opened} goodWhenUp={false} />}>
          <Sparkline values={points.map((p: any) => p.opened)} label="Weekly opened" />
        </Kpi>
        <Kpi label="SLA compliance" value={<RatioValue ratio={t.sla_compliance} digits={1} />} icon="target" tone="teal"
          foot={<Delta cur={t.sla_compliance.value} base={t.baseline_sla_compliance.value} pct />}>
          <Sparkline values={points.map((p: any) => p.sla_compliance)} color="#0f9d8a" label="Weekly SLA compliance" />
        </Kpi>
        <Kpi label="Open backlog" value={fmtNum(t.backlog)} icon="inbox" tone="violet" foot={`${fmtNum(t.aged_backlog)} aged · ${fmtNum(t.open_breached)} already past target`}>
          <Sparkline values={points.map((p: any) => p.backlog)} color="#7c3aed" label="Weekly backlog" />
        </Kpi>
        <Kpi label="Reassignment rate" value={<RatioValue ratio={t.reassignment_rate} digits={1} />} icon="refresh" tone="amber" foot={`${fmtNum(t.reassignment_rate.numerator)} of ${fmtNum(t.reassignment_rate.denominator)} closed items with event coverage`} />
      </div>
      <div className="grid g-main top section">
        <Card title="Demand and throughput" sub="Weekly opened versus closed, 12 weeks to the cut-off">
          {points.length ? <LineChart label="Weekly opened and closed work items" labels={labels}
            series={[{ name: "Opened", values: points.map((p: any) => p.opened), color: "#2563eb" }, { name: "Closed", values: points.map((p: any) => p.closed), color: "#0f9d8a" },
              { name: "Open backlog", values: points.map((p: any) => p.backlog), color: "#7c3aed", dashed: true }]} /> : <Empty title="No trend available" />}
        </Card>
        <Card title="Signals" sub={`${d.signals.length} raised by rule, highest severity first`} action={<Link className="btn btn-ghost btn-sm" href="/portfolio/signals">All signals</Link>}>
          {d.signals.length === 0 ? <Empty title="No signals raised" icon="check">Every evaluated rule is within threshold.</Empty> : (
            <ul className="list">{d.signals.slice(0, 6).map((x: any) => (
              <li key={`${x.offering.key}-${x.kind}`} style={{ alignItems: "flex-start" }}>
                <span style={{ display: "flex", gap: ".6rem" }}><span className={`icon-tile tile-${x.severity === "high" ? "rose" : "amber"}`} style={{ width: 30, height: 30, borderRadius: 8, display: "grid", placeItems: "center", flex: "none" }}><Icon name={SIGNAL_ICON[x.kind]} size={15} /></span>
                  <span><b><Link href={`/portfolio/${x.offering.key}${qs({ date: sp.date, window: sp.window })}`}>{x.offering.name}</Link></b> · {x.label}<span className="cell-sub">{signalText(x)}</span></span></span>
                <Badge tone={x.severity === "high" ? "bad" : "warn"}>{x.severity}</Badge>
              </li>
            ))}</ul>
          )}
        </Card>
      </div>
      <Card flush title="Offering health" sub="Current window; select an offering for its trend, SLA by priority and evidence" className="section">
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Offering</th><th className="num">Opened</th><th className="num">Closed</th><th>SLA compliance</th><th className="num">Median resolution</th><th className="num">Backlog</th><th>Reassigned</th><th>Signals</th></tr></thead>
          <tbody>{d.offerings.map((o: any) => { const c = o.current; const raised = o.signals.filter((x: any) => x.status === "raised"); return (
            <tr key={o.offering.key}>
              <th scope="row"><Link href={`/portfolio/${o.offering.key}${qs({ date: sp.date, window: sp.window })}`}>{o.offering.name}</Link><span className="cell-sub">{o.offering.criticality ?? "—"} criticality</span></th>
              <td className="num">{fmtNum(c.opened)}<span className="cell-sub"><Delta cur={c.opened} base={o.baseline.opened} goodWhenUp={false} compact /></span></td>
              <td className="num">{fmtNum(c.closed)}</td>
              <td style={{ minWidth: 150 }}>
                {c.sla_compliance.value === null ? <RatioValue ratio={c.sla_compliance} /> : <>
                  <b style={{ color: complianceTone(c.sla_compliance.value) }}>{fmtPct(c.sla_compliance.value)}</b> <span className="small muted">{c.sla_compliance.numerator}/{c.sla_compliance.denominator}</span>
                  <div className="progress" style={{ marginTop: 4 }}><span style={{ width: `${c.sla_compliance.value * 100}%`, background: complianceTone(c.sla_compliance.value) }} /></div></>}
              </td>
              <td className="num">{c.median_resolution_hours.value === null ? <RatioValue ratio={c.median_resolution_hours} /> : fmtHours(c.median_resolution_hours.value)}</td>
              <td className="num">{fmtNum(c.backlog)}<span className="cell-sub">{c.aged_backlog} aged</span></td>
              <td><RatioValue ratio={c.reassignment_rate} /></td>
              <td>{raised.length === 0 ? <Badge tone="ok">none</Badge> : raised.map((x: any) => <Badge key={x.kind} tone={x.severity === "high" ? "bad" : "warn"}>{x.kind.replace(/_/g, " ")}</Badge>)}</td>
            </tr>); })}</tbody>
        </table></div>
      </Card>
      <div className="grid g2 section">
        <Card title="SLA compliance by offering" sub="Met ÷ measured, current window">
          <BarChart label="SLA compliance by offering" height={190} format={(v) => `${Math.round(v * 100)}%`}
            data={d.offerings.map((o: any) => ({ label: o.offering.name, value: o.current.sla_compliance.value, color: complianceTone(o.current.sla_compliance.value) }))} />
          <p className="small muted">“n/a” means the measure is unavailable (sample below the policy minimum or no event coverage) — it is not zero.</p>
        </Card>
        <Card title="Backlog age at cut-off" sub={`${fmtNum(t.backlog)} open items across the portfolio`}>
          <StackedBar label="Backlog by age" segments={(d.offerings[0]?.current.aging ?? []).map((a: any, i: number) => ({ label: a.bucket, value: aging[i] ?? 0, color: AGE_COLORS[i] }))} />
          <div className="divider" />
          {can(s, "briefs.manage") ? (
            <form action={saveBrief} className="form">
              <input type="hidden" name="cutoff" value={d.cutoff} /><input type="hidden" name="window" value={d.window_days} />
              <label className="field">Save this view as a review brief<span className="hint">Pins the cut-off, policy v{d.policy.version} and every figure shown</span>
                <input name="title" maxLength={160} placeholder={`Portfolio review · ${fmtDate(d.cutoff)}`} /></label>
              <button className="btn btn-primary" type="submit">Save review brief</button>
            </form>
          ) : <p className="small muted">Stored review briefs are listed under <Link href="/briefs">Review briefs</Link>.</p>}
        </Card>
      </div>
      <SyntheticNotice>Targets and thresholds come from a <b>synthetic</b> measurement policy for demonstration. They are not approved production SLAs.</SyntheticNotice>
    </>
  );
}
