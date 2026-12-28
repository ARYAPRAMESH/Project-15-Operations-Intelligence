import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { StackedBar } from "../../_components/charts";
import { SCENARIO_LABEL, StateBadge, scheduleText, segments } from "../../_components/integrations";
import { Card, Empty, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../_components/ui";

export const metadata = { title: "Integration centre" };

async function create(f: FormData) {
  "use server";
  const r = await api<any>("/api/v1/integrations/connections", { json: { name: f.get("name"), provider: "scripted", table_name: f.get("table_name"),
    namespace: f.get("namespace"), page_size: Number(f.get("page_size")), schedule: f.get("schedule"), scenario: f.get("scenario"),
    credential_ref: f.get("credential_ref") || undefined } });
  if (r.ok) redirect(`/integrations/${r.data.id}?ok=${encodeURIComponent("Connection created. Test it, then run a sync.")}`);
  redirect(flash("/integrations", r, ""));
}

/** Health as the health view defines it (server-side): a successful last run with stale source data is "stale", not healthy. */
function stateOf(c: any) {
  return c.health?.state ?? (!c.enabled ? "disabled" : c.last_job ? c.last_job.state : "never_synced");
}

export default async function Integrations({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const res = await load("/api/v1/integrations/connections");
  if (!res.ok) return <><PageHeader eyebrow="Operational data" title="Integration centre" /><Unavailable error={res.error} /></>;
  const d = res.data;
  const records = d.items.reduce((a: number, c: any) => a + (c.last_job?.counts?.seen ?? 0), 0);
  return (
    <>
      <PageHeader eyebrow="Operational data" title="Integration centre">
        Read-only connections to source systems. Records arrive through the same canonical pipeline as uploads, on the same source namespace, so equivalent records keep one identity.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="alert alert-info section"><Icon name="shield" /><div><b>Read-only by design.</b> Adapters issue bounded GET requests only; external write-back is disabled (P10 not authorized).
        {d.live_approved ? " Live access is approved in this deployment." : " Live ServiceNow access is not approved here, so only the deterministic synthetic adapter runs."}</div></div>
      <div className="grid g4 section">
        <Kpi label="Connections" value={d.items.length} icon="plug" foot={`${d.items.filter((c: any) => c.enabled).length} enabled`} />
        <Kpi label="Healthy" value={d.items.filter((c: any) => stateOf(c) === "healthy").length} icon="check" tone="teal" foot="Last sync succeeded and data is within the freshness policy" />
        <Kpi label="Needs attention" value={d.items.filter((c: any) => ["blocked", "failed", "stale"].includes(stateOf(c))).length} icon="alert" tone="rose" foot="Blocked, failed or stale" />
        <Kpi label="Rows read (last syncs)" value={fmtNum(records)} icon="activity" tone="violet" foot="Reconciled per page" />
      </div>
      <div className="grid g-main">
        <Card flush title="Connections">
          {d.items.length === 0 ? <Empty title="No connections" icon="plug" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Connection</th><th>Status</th><th>Watermark</th><th style={{ minWidth: 200 }}>Last sync</th></tr></thead>
              <tbody>{d.items.map((c: any) => (
                <tr key={c.id}><th scope="row"><Link href={`/integrations/${c.id}`}>{c.name}</Link>
                  <span className="cell-sub">{c.table_name} · {c.provider === "scripted" ? `synthetic adapter · ${SCENARIO_LABEL[c.scenario]}` : "ServiceNow Table API"} · {scheduleText(c.schedule)}</span></th>
                  <td><StateBadge state={stateOf(c)} />{c.last_job?.error_code ? <span className="cell-sub">{c.last_job.error_code.replace(/_/g, " ").toLowerCase()}</span>
                    : stateOf(c) === "stale" && <span className="cell-sub">source data {fmtNum(c.health.source_lag_hours)} h old (policy {fmtNum(c.health.freshness_threshold_hours)} h)</span>}</td>
                  <td className="small nowrap">{c.watermark ? fmtDate(c.watermark, true) : "—"}</td>
                  <td>{c.last_job ? <><StackedBar label="Last sync dispositions" segments={segments(c.last_job.counts)} />
                    <span className="cell-sub">{c.last_job.finished_at ? fmtDate(c.last_job.finished_at, true) : "in progress"}</span></> : <span className="muted small">—</span>}</td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        {d.can_manage ? (
          <Card title="New connection" sub="Synthetic ServiceNow-style adapter">
            <form action={create} className="form">
              <label className="field">Name<input name="name" required minLength={3} maxLength={120} /></label>
              <label className="field">Source table<select name="table_name"><option value="incident">incident</option><option value="sn_customerservice_case">sn_customerservice_case</option></select></label>
              <label className="field">Source namespace<select name="namespace">{d.namespaces.map((n: any) => <option key={n.namespace} value={n.namespace}>{n.namespace} · {n.name}</option>)}</select></label>
              <div className="grid g2"><label className="field">Page size<input name="page_size" type="number" min={10} max={500} defaultValue={250} /></label>
                <label className="field">Schedule <span className="hint">Stored; not run automatically here</span><select name="schedule"><option>manual</option><option>hourly</option><option>daily</option></select></label></div>
              <label className="field">Source behaviour <span className="hint">Synthetic scenario</span><select name="scenario">{Object.entries(SCENARIO_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
              <label className="field">Credential reference <span className="hint">Optional · env:NAME, never the secret</span><input name="credential_ref" placeholder="env:SN_READ_TOKEN" pattern="env:[A-Z][A-Z0-9_]{2,63}" /></label>
              <button className="btn btn-primary" type="submit">Create connection</button>
            </form>
          </Card>
        ) : <Card title="Access"><p className="small muted" style={{ margin: 0 }}>You can view connection health and reconciliation. Data stewards configure and run syncs.</p></Card>}
      </div>
    </>
  );
}
