import Link from "next/link";
import { load } from "../../../_lib/api";
import { BarChart } from "../../../_components/charts";
import { Badge, Card, Empty, Kpi, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Recurring issue" };

export default async function Recurrence({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const res = await load(`/api/v1/improvement/recurrences/${id}/evidence`);
  if (!res.ok) return <><PageHeader eyebrow="Continuous improvement" title="Recurring issue" /><Unavailable error={res.error} /></>;
  const { group: g, members, weekly, knowledge_gaps: gaps, improvements } = res.data;
  const closed = members.filter((m: any) => m.closed_at).length;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/improvement">Recurring issues</Link> / {g.offering}</nav>
      <PageHeader eyebrow={`Recurring issue · ${g.offering}`} title={g.label} actions={<Badge tone="neutral">{g.signature_version}</Badge>}>
        Signature <span className="mono">“{g.signature}”</span> · {g.record_type} · window {fmtDate(g.window_start)} – {fmtDate(g.cutoff)}
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label="Records" value={g.member_count} icon="file" foot="Matching the signature" />
        <Kpi label="Still open" value={g.member_count - closed} icon="clock" tone="amber" foot={`${closed} closed`} />
        <Kpi label="First seen" value={fmtDate(g.first_seen)} icon="calendar" tone="violet" foot={`Last ${fmtDate(g.last_seen)}`} />
        <Kpi label="Knowledge gaps" value={gaps.filter((k: any) => k.status === "open").length} icon="bulb" tone="teal" foot={`${improvements.length} linked improvement${improvements.length === 1 ? "" : "s"}`} />
      </div>
      <div className="grid g-main section">
        <Card title="Weekly occurrences" sub="Records opened per week in the window">
          <BarChart label="Weekly occurrences" height={170} data={weekly.map((v: number, i: number) => ({ label: `W${i + 1}`, value: v, color: "#7c3aed" }))} />
        </Card>
        <div className="stack">
          <Card title="Knowledge gaps">
            {gaps.length === 0 ? <Empty title="None recorded" /> : <ul className="list">{gaps.map((k: any) => (
              <li key={k.id}><span className="small">{k.observed_failure}<span className="cell-sub">{k.owner_team} · {k.created_by} · {fmtDate(k.created_at)}</span></span>
                <Badge tone={k.status === "open" ? "warn" : "ok"}>{k.status}</Badge></li>))}</ul>}
          </Card>
          <Card title="Improvements">
            {improvements.length === 0 ? <p className="small muted" style={{ margin: 0 }}>No improvement tracks this issue yet. Create one from the <Link href="/improvements">improvement register</Link>.</p> :
              <ul className="list">{improvements.map((i: any) => <li key={i.id}><Link href={`/improvements/${i.id}`}>{i.title}</Link></li>)}</ul>}
          </Card>
        </div>
      </div>
      <Card flush title="Member evidence" sub="Each record and why it belongs to the group">
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Record</th><th>Title</th><th>Priority</th><th>Status</th><th>Opened</th><th>Reason</th></tr></thead>
          <tbody>{members.map((m: any) => (
            <tr key={m.id}><th scope="row"><Link className="mono" href={`/work-items/${m.id}`}>{m.source_id}</Link></th><td>{m.title}</td><td>{m.priority ?? "—"}</td>
              <td>{m.status}</td><td className="small nowrap">{fmtDate(m.opened_at)}</td><td className="small muted">{m.reason}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>
    </>
  );
}
