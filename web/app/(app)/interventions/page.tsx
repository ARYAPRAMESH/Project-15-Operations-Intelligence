import Link from "next/link";
import { load, qs } from "../../_lib/api";
import { IV_LABEL, IV_TONE } from "../../_components/labels";
import { StatusBar } from "../../_components/lifecycle";
import { Badge, Card, Empty, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Interventions" };

export default async function Interventions({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const [res, all] = await Promise.all([load(`/api/v1/interventions${qs({ status: sp.status })}`), load("/api/v1/interventions")]);
  if (!res.ok || !all.ok) return <><PageHeader eyebrow="Management decisions" title="Interventions" /><Unavailable error={(res.ok ? all : res as any).error} /></>;
  const by = all.data.by_status, open = all.data.items.filter((i: any) => !["completed", "cancelled"].includes(i.status));
  const tabs: [string, string][] = [["", "All"], ["planned", "Planned"], ["in_progress", "In progress"], ["blocked", "Blocked"], ["escalated", "Escalated"], ["completed", "Completed"], ["cancelled", "Cancelled"]];
  return (
    <>
      <PageHeader eyebrow="Management decisions" title="Interventions" actions={<Link className="btn" href="/interventions/escalations">Escalations and blockers</Link>}>
        Approved actions with a responsible team, a due date and an outcome review date. Every status change carries a reason.
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label="Open" value={open.length} icon="target" foot="Planned, in progress, blocked or escalated" />
        <Kpi label="Overdue" value={open.filter((i: any) => i.overdue).length} icon="clock" tone="rose" foot="Past their due date" />
        <Kpi label="Blocked or escalated" value={(by.blocked ?? 0) + (by.escalated ?? 0)} icon="alert" tone="amber" foot={<Link href="/interventions/escalations">Review</Link>} />
        <Kpi label="Completed" value={by.completed ?? 0} icon="check" tone="teal" foot="Awaiting outcome review" />
      </div>
      <Card title="Status distribution" className="section"><StatusBar counts={by} /></Card>
      <nav className="tabs" aria-label="Status">{tabs.map(([k, l]) => <Link key={k} href={`/interventions${qs({ status: k })}`} aria-current={(sp.status ?? "") === k ? "page" : undefined}>{l}</Link>)}</nav>
      <Card flush title={`${res.data.items.length} interventions`}>
        {res.data.items.length === 0 ? <Empty title="No interventions in this view" icon="target" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Intervention</th><th>Offering</th><th>Owner</th><th>Status</th><th>Due</th><th>Outcome review</th></tr></thead>
            <tbody>{res.data.items.map((i: any) => (
              <tr key={i.id}>
                <th scope="row"><Link href={`/interventions/${i.id}`}>{i.title}</Link>{i.blocker && <span className="cell-sub">Blocker: {i.blocker}</span>}</th>
                <td>{i.offering}</td><td>{i.owner_team}{i.owner_name && <span className="cell-sub">{i.owner_name}</span>}</td>
                <td><Badge tone={IV_TONE[i.status]}>{IV_LABEL[i.status]}</Badge></td>
                <td className="small nowrap">{fmtDate(i.due_at)}{i.overdue && <span className="cell-sub"><Badge tone="bad">overdue</Badge></span>}</td>
                <td className="small nowrap">{fmtDate(i.review_at)}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  );
}
