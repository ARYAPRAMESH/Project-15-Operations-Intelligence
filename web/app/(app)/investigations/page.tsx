import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { RUN_LABEL as STATE_LABEL, RUN_TONE as STATE_TONE } from "../../_components/labels";
import { SIGNAL_ICON, signalText } from "../../_components/measures";
import { Badge, Card, Empty, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Investigations" };

async function startRun(formData: FormData) {
  "use server";
  const result = await api<{ id: string }>("/api/v1/investigations", { json: {
    offering: formData.get("offering"), question: formData.get("question") || undefined, signal_kind: formData.get("signal_kind") || undefined,
  } });
  if (result.ok) redirect(`/investigations/${result.data.id}?ok=${encodeURIComponent("Investigation queued — the agent is gathering evidence.")}`);
  redirect(flash("/investigations", result, ""));
}


export default async function Investigations({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const [q, offerings, signals] = await Promise.all([load("/api/v1/investigations/queue"), load("/api/v1/offerings"), load("/api/v1/portfolio/signals")]);
  if (!q.ok) return <><PageHeader eyebrow="Agentic investigation" title="Investigation queue" /><Unavailable error={q.error} /></>;
  const d = q.data, c = d.counts;
  const investigated = new Set(d.items.map((i: any) => `${i.offering_key}:${i.signal_kind}`));
  const suggestions = signals.ok ? signals.data.raised.filter((s: any) => !investigated.has(`${s.offering.key}:${s.kind}`)).slice(0, 4) : [];
  return (
    <>
      <PageHeader eyebrow="Agentic investigation" title="Investigation queue">
        An AI agent reads scoped, read-only evidence and drafts a finding with competing hypotheses, citations and data gaps.
        Drafts never publish themselves: every finding waits for a human reviewer.
      </PageHeader>
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g4 section">
        <Kpi label="Awaiting review" value={c.draft ?? 0} icon="inbox" foot="Draft findings" />
        <Kpi label="Needs evidence" value={c.needs_evidence ?? 0} icon="search" tone="amber" foot="Returned by a reviewer" />
        <Kpi label="Accepted" value={c.accepted ?? 0} icon="check" tone="teal" foot="Ready for a management decision" />
        <Kpi label="Failed or blocked runs" value={(c.failed ?? 0) + (c.blocked ?? 0)} icon="alert" tone="rose" foot={<Link href="/ai-status">Provider status</Link>} />
      </div>
      <div className="grid g-main">
        <Card flush title="Runs and findings" sub="Newest first; scope-filtered to the offerings you can see">
          {d.items.length === 0 ? <Empty title="No investigations yet" icon="search" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Investigation</th><th>Offering</th><th>Run</th><th>Finding</th><th>Requested</th></tr></thead>
              <tbody>{d.items.map((i: any) => (
                <tr key={i.id}>
                  <th scope="row"><Link href={`/investigations/${i.id}`}>{i.finding_title ?? i.question}</Link><span className="cell-sub">{i.profile_key} · {i.provider}</span></th>
                  <td>{i.offering}</td>
                  <td><Badge tone={STATE_TONE[i.state]}>{STATE_LABEL[i.state]}</Badge>{i.failure_code && <span className="cell-sub mono">{i.failure_code}</span>}</td>
                  <td>{i.finding_id ? <Link href={`/findings/${i.finding_id}`}><Badge tone={i.finding_status === "accepted" ? "ok" : i.finding_status === "dismissed" ? "neutral" : "warn"}>{i.finding_status.replace("_", " ")} · r{i.current_revision}</Badge></Link> : <span className="muted">—</span>}</td>
                  <td className="small nowrap">{i.requested_by}<span className="cell-sub">{fmtDate(i.created_at, true)}</span></td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <div className="stack">
          {d.can_start && offerings.ok && (
            <Card title="Start an investigation" sub="Pinned to one offering, the current data cut-off and policy">
              <form action={startRun} className="form">
                <label className="field">Offering<select name="offering" required>{offerings.data.items.filter((o: any) => (d.start_offerings ?? []).includes(o.key)).map((o: any) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>
                <label className="field">Question<textarea name="question" rows={3} maxLength={500} placeholder="Why has SLA compliance deteriorated, and are handoffs involved?" /></label>
                <button className="btn btn-primary" type="submit">Start investigation</button>
                <span className="small muted">Uses the organization's default agent profile. Profiles and credentials are configured by the deployment, not here.</span>
              </form>
            </Card>
          )}
          <Card title="Suggested from signals" sub="Raised rules without an investigation yet">
            {suggestions.length === 0 ? <Empty title="Nothing pending" icon="check" /> : (
              <ul className="list">{suggestions.map((s: any) => (
                <li key={`${s.offering.key}-${s.kind}`} style={{ alignItems: "flex-start" }}>
                  <span style={{ display: "flex", gap: ".5rem" }}><Icon name={SIGNAL_ICON[s.kind]} size={16} /><span><b>{s.offering.name}</b> · {s.label}<span className="cell-sub">{signalText(s)}</span></span></span>
                  {(d.start_offerings ?? []).includes(s.offering.key) && <form action={startRun}><input type="hidden" name="offering" value={s.offering.key} /><input type="hidden" name="signal_kind" value={s.kind} />
                    <input type="hidden" name="question" value={`Investigate the ${s.label.toLowerCase()} signal for ${s.offering.name}.`} />
                    <button className="btn btn-sm" type="submit">Investigate</button></form>}
                </li>
              ))}</ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
