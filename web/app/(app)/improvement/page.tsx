import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { Badge, Card, Empty, Flash, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Recurring issues" };

async function refresh() {
  "use server";
  const r = await api<any>("/api/v1/improvement/recurrences/refresh", { json: {} });
  redirect(flash("/improvement", r, r.ok ? `Recurrences refreshed: ${r.data.groups} groups as of the data cut-off.` : ""));
}

export default async function Recurrences({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const res = await load("/api/v1/improvement/recurrences");
  if (!res.ok) return <><PageHeader eyebrow="Continuous improvement" title="Recurring issues" /><Unavailable error={res.error} /></>;
  const d = res.data, items = d.items;
  const top = items.slice(0, 8), max = Math.max(1, ...top.map((g: any) => g.member_count));
  const offerings = new Set(items.map((g: any) => g.offering_key)).size;
  return (
    <>
      <PageHeader eyebrow="Continuous improvement" title="Recurring issues"
        actions={d.can_manage && <form action={refresh}><button className="btn" type="submit">Refresh from latest data</button></form>}>
        Records whose normalized title repeats within an offering ({d.signature_version}). A group needs at least {d.min_members} records opened in the last {d.window_days} days.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="grid g4 section">
        <Kpi label="Recurring issues" value={items.length} icon="refresh" foot={`Across ${offerings} offerings`} />
        <Kpi label="Records in groups" value={items.reduce((a: number, g: any) => a + g.member_count, 0)} icon="file" tone="violet" foot="Member evidence available" />
        <Kpi label="With an improvement" value={items.filter((g: any) => g.improvements > 0).length} icon="target" tone="teal" foot={<Link href="/improvements">Improvement register</Link>} />
        <Kpi label="Open knowledge gaps" value={items.reduce((a: number, g: any) => a + g.open_gaps, 0)} icon="bulb" tone="amber" foot="Missing or wrong guidance" />
      </div>
      <div className="grid g-main">
        <Card flush title="All recurring issues" sub="Largest first">
          {items.length === 0 ? <Empty title="No recurring issues meet the minimum" icon="check" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Issue</th><th>Offering</th><th className="num">Records</th><th>Last seen</th><th>Follow-up</th></tr></thead>
              <tbody>{items.map((g: any) => (
                <tr key={g.id}><th scope="row"><Link href={`/improvement/${g.id}`}>{g.label}</Link><span className="cell-sub">{g.record_type}</span></th>
                  <td>{g.offering}</td><td className="num">{g.member_count}</td><td className="small nowrap">{fmtDate(g.last_seen)}</td>
                  <td>{g.improvements > 0 ? <Badge tone="ok">improvement</Badge> : <span className="muted small">none</span>} {g.open_gaps > 0 && <Badge tone="warn">{g.open_gaps} gap</Badge>}</td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <Card title="Top recurring issues" sub="Records per signature">
          <ul className="list">{top.map((g: any) => (
            <li key={g.id} style={{ display: "grid", gridTemplateColumns: "1fr 90px 2rem", gap: ".6rem", alignItems: "center" }}>
              <Link href={`/improvement/${g.id}`} className="small">{g.label}<span className="cell-sub">{g.offering}</span></Link>
              <div className="progress"><span style={{ width: `${(100 * g.member_count) / max}%`, background: "#7c3aed" }} /></div>
              <span className="right small"><b>{g.member_count}</b></span></li>
          ))}</ul>
        </Card>
      </div>
    </>
  );
}
