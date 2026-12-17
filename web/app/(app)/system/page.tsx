import { api, session } from "../../_lib/api";
import { Badge, Card, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "System status" };

export default async function System() {
  await session();
  const [ready, summary] = await Promise.all([api("/health/ready", { token: null }), api("/api/v1/foundation/summary", { token: null })]);
  return (
    <>
      <PageHeader eyebrow="Governance" title="System status">Runtime health of the API, database schema and background worker (P00 foundation checks).</PageHeader>
      <div className="grid g3">
        <Kpi label="API readiness" value={ready.ok ? "Ready" : "Unavailable"} icon="server" tone={ready.ok ? "teal" : "rose"} foot={ready.ok ? `Schema ${ready.data.schema_revision}` : "Database or schema not ready"} />
        <Kpi label="Background worker" value={summary.ok ? summary.data.worker.state : "—"} icon="activity" tone={summary.ok && summary.data.worker.state === "active" ? "teal" : "amber"} foot={summary.ok && summary.data.worker.last_seen ? `Last heartbeat ${fmtDate(summary.data.worker.last_seen, true)}` : "No heartbeat"} />
        <Kpi label="Completed probes" value={summary.ok ? summary.data.jobs.succeeded ?? 0 : "—"} icon="check" tone="violet" foot="Durable P00 probe job" />
      </div>
      {!summary.ok ? <div className="section"><Unavailable error={summary.error} /></div> : (
        <Card title="Foundation sample workload" sub="Synthetic P00 projection" flush className="section">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Offering</th><th className="num">Open</th><th className="num">Total</th><th>Mode</th></tr></thead>
            <tbody>{summary.data.offerings.map((o: any) => <tr key={o.name}><th scope="row">{o.name}</th><td className="num">{o.open}</td><td className="num">{o.total}</td><td><Badge tone="synthetic">{summary.data.mode}</Badge></td></tr>)}</tbody>
          </table></div>
        </Card>
      )}
    </>
  );
}
