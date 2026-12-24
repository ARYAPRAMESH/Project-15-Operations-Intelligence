import { load } from "../../../_lib/api";
import { BarChart } from "../../../_components/charts";
import { Badge, Card, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Team workload" };

export default async function Workload() {
  const res = await load("/api/v1/workforce/workload");
  if (!res.ok) return <><PageHeader eyebrow="Workforce intelligence" title="Team workload" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <PageHeader eyebrow="Workforce intelligence" title="Team workload">
        Demand compared with rostered specialist capacity, {d.window ? `${fmtDate(d.window.start)} – ${fmtDate(d.window.end)}` : "no roster window"}.
      </PageHeader>
      <div className="alert alert-info section"><Icon name="users" /><div>{d.principle}</div></div>
      <Card title="What these measures mean" sub="Offering-level definitions; none of them describes an individual" className="section">
        <dl className="kv">
          <dt>Workload (demand)</dt><dd>Work items opened in the window, attributed to the offering recorded at the time.</dd>
          <dt>Capacity</dt><dd>Rostered hours in the window, each roster assignment counted once. Shifts without roster evidence are flagged; capacity is then understated, not zero.</dd>
          <dt>New items per rostered hour</dt><dd>Demand intensity: workload divided by capacity. It is not utilization (time on task is not recorded) and not performance.</dd>
          <dt>Closed</dt><dd>Items closed in the window by the offering as a whole. Closure counts are not a measure of anyone&apos;s productivity.</dd>
        </dl>
      </Card>
      <div className="grid g-main">
        <Card title="New work per rostered hour" sub="Higher means more demand for the same capacity">
          <BarChart label="Items per rostered hour by offering" height={200} format={(v) => v.toFixed(2)}
            data={d.items.map((i: any) => ({ label: i.offering, value: i.items_per_rostered_hour, color: i.unrostered_shifts ? "#d97706" : "#2563eb" }))} />
        </Card>
        <Card flush title="Offerings">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Offering</th><th className="num">Opened (demand)</th><th className="num">Closed</th><th className="num">Rostered hours (capacity)</th><th className="num">New items per rostered hour</th></tr></thead>
            <tbody>{d.items.map((i: any) => (
              <tr key={i.offering_key}><th scope="row">{i.offering}{i.note && <span className="cell-sub"><Badge tone="warn">{i.unrostered_shifts} shifts without roster</Badge></span>}</th>
                <td className="num">{i.opened}</td><td className="num">{i.closed}</td><td className="num">{i.rostered_hours}</td><td className="num">{i.items_per_rostered_hour ?? <span className="muted small">no roster evidence</span>}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      </div>
    </>
  );
}
