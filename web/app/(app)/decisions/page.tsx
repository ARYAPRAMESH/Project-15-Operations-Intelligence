import Link from "next/link";
import { load } from "../../_lib/api";
import { DECISION_LABEL, DSTATE_LABEL } from "../../_components/labels";
import { Badge, Card, Empty, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Decision inbox" };
const DTONE: Record<string, string> = { awaiting: "warn", delegated: "violet", deferred: "neutral" };
const KTONE: Record<string, string> = { approve: "ok", revise: "warn", reject: "neutral", delegate: "violet", defer: "info" };

export default async function Inbox() {
  const res = await load("/api/v1/decisions/inbox");
  if (!res.ok) return <><PageHeader eyebrow="Management decisions" title="Decision inbox" /><Unavailable error={res.error} /></>;
  const { items, recent } = res.data;
  const n = (s: string) => items.filter((i: any) => i.decision_state === s).length;
  return (
    <>
      <PageHeader eyebrow="Management decisions" title="Decision inbox">
        Accepted findings waiting for a management decision. Approving creates one scoped intervention with an owner, a due date and an outcome review date.
        Decisions are internal only — nothing is written back to source systems.
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label="Awaiting decision" value={n("awaiting")} icon="gavel" foot="Accepted findings" />
        <Kpi label="Delegated" value={n("delegated")} icon="users" tone="violet" foot={`${items.filter((i: any) => i.delegated_to_me).length} delegated to you`} />
        <Kpi label="Deferred" value={n("deferred")} icon="clock" tone="amber" foot="Return on their review date" />
        <Kpi label="Decisions recorded" value={recent.length} icon="check" tone="teal" foot="Most recent 15 shown below" />
      </div>
      <div className="grid g-main">
        <Card flush title="Findings to decide" sub="Each decision binds to the exact finding revision shown">
          {items.length === 0 ? <Empty title="Inbox clear" icon="check">No accepted findings are waiting for you.</Empty> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Finding</th><th>Offering</th><th>State</th><th className="num">Revision</th><th>Accepted</th></tr></thead>
              <tbody>{items.map((i: any) => (
                <tr key={i.id}>
                  <th scope="row"><Link href={`/decisions/${i.id}`}>{i.title}</Link><span className="cell-sub">{i.hypotheses} hypotheses</span></th>
                  <td>{i.offering}</td>
                  <td><Badge tone={DTONE[i.decision_state]}>{DSTATE_LABEL[i.decision_state]}</Badge>
                    {i.decision_state === "delegated" && <span className="cell-sub">to {i.delegated_to_me ? "you" : i.delegated_to_name}</span>}
                    {i.decision_state === "deferred" && <span className="cell-sub">until {fmtDate(i.deferred_until)}</span>}</td>
                  <td className="num">r{i.current_revision}</td><td className="small nowrap">{fmtDate(i.updated_at, true)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <Card title="Recent decisions" sub="Append-only and audited">
          {recent.length === 0 ? <Empty title="No decisions yet" /> : (
            <ol className="timeline">{recent.map((d: any) => (
              <li key={d.id}><Badge tone={KTONE[d.kind]}>{DECISION_LABEL[d.kind]}</Badge> <Link href={`/decisions/${d.finding_id}`} className="small">{d.title}</Link>
                <div className="small muted">{d.actor} · r{d.finding_revision} · {fmtDate(d.created_at, true)}</div>
                {d.intervention_id && <div className="small"><Link href={`/interventions/${d.intervention_id}`}>View intervention →</Link></div>}</li>
            ))}</ol>
          )}
        </Card>
      </div>
    </>
  );
}
