import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { BarChart, StackedBar } from "../../../_components/charts";
import { ERROR_HELP, SCENARIO_LABEL, StateBadge, scheduleText, segments } from "../../../_components/integrations";
import { Card, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../../_components/ui";

export const metadata = { title: "Connection" };

async function runSync(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api<any>(`/api/v1/integrations/connections/${id}/sync`, { method: "POST" });
  if (r.ok) redirect(`/integrations/jobs/${r.data.sync_job_id}?ok=${encodeURIComponent("Sync queued. Pages commit with their checkpoint.")}`);
  redirect(flash(`/integrations/${id}`, r, ""));
}
async function testConn(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api<any>(`/api/v1/integrations/connections/${id}/test`, { method: "POST" });
  if (r.ok && r.data.ok) redirect(`/integrations/${id}?ok=${encodeURIComponent(`Connection test passed: read-only metadata for ${r.data.metadata.table}, about ${r.data.metadata.estimated_rows} rows.`)}`);
  if (r.ok) redirect(`/integrations/${id}?error=${r.data.code}&msg=${encodeURIComponent(r.data.detail ?? "")}`);
  redirect(flash(`/integrations/${id}`, r, ""));
}
async function configure(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api(`/api/v1/integrations/connections/${id}/configuration`, { method: "PUT", json: { expected_version: Number(f.get("v")),
    fields: f.getAll("field").map(String), page_size: Number(f.get("page_size")), overlap_minutes: Number(f.get("overlap_minutes")),
    max_retries: Number(f.get("max_retries")), schedule: f.get("schedule"), scenario: f.get("scenario") ?? undefined, enabled: f.get("enabled") === "on",
    credential_ref: f.get("credential_ref") || null } });
  redirect(flash(`/integrations/${id}`, r, "Configuration saved as a new version."));
}

export default async function Connection({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const [rec, hl, list] = await Promise.all([load(`/api/v1/integrations/connections/${id}/reconciliation`), load(`/api/v1/integrations/connections/${id}/health`),
    load("/api/v1/integrations/connections")]);
  if (!rec.ok) return <><PageHeader eyebrow="Integration centre" title="Connection" /><Unavailable error={rec.error} /></>;
  if (!hl.ok) return <><PageHeader eyebrow="Integration centre" title="Connection" /><Unavailable error={hl.error} /></>;
  const { connection: c, jobs, discrepancies, canonical_records, namespace } = rec.data;
  const h = hl.data;
  const canManage = list.ok && list.data.can_manage;
  const fields: string[] = list.ok ? list.data.allowed_fields : c.fields;
  const required: string[] = list.ok ? list.data.required_fields : [];
  const err = h.last_job?.error_code;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/integrations">Integration centre</Link> / {c.name}</nav>
      <PageHeader eyebrow={`Connection · ${c.table_name}`} title={c.name} actions={<StateBadge state={h.state} />}>
        {c.provider === "scripted" ? `Deterministic synthetic adapter (${SCENARIO_LABEL[c.scenario]})` : `ServiceNow Table API · endpoint ${c.endpoint_ref}`} · namespace <b>{namespace}</b> · {scheduleText(c.schedule)} · configuration v{c.version}
      </PageHeader>
      <Flash searchParams={searchParams} />
      {err && ERROR_HELP[err] && <div className="alert alert-bad section"><Icon name="alert" /><div><b>{err.replace(/_/g, " ")}</b> — {ERROR_HELP[err]}</div></div>}
      {h.state === "stale" && <div className="alert alert-warn section"><Icon name="clock" /><div>Source data is {h.source_lag_hours} hours behind, beyond the {h.freshness_threshold_hours}-hour freshness policy.</div></div>}
      <div className="grid g4 section">
        <Kpi label="Watermark" value={h.watermark ? fmtDate(h.watermark, true) : "—"} icon="clock" foot={`(updated_at, sys_id) cursor · ${c.overlap_minutes} min overlap`} />
        <Kpi label="Source lag" value={h.source_lag_hours ?? "—"} unit={h.source_lag_hours !== null ? "h" : undefined} icon="activity" tone={h.state === "stale" ? "amber" : "teal"} foot={`Freshness policy ${h.freshness_threshold_hours} h`} />
        <Kpi label="Last success" value={h.last_success ? fmtDate(h.last_success, true) : "—"} icon="check" tone="teal" foot={`${jobs.length} sync runs`} />
        <Kpi label="Canonical records" value={fmtNum(canonical_records)} icon="layers" tone="violet" foot={`Shared with uploads in “${namespace}”`} />
      </div>
      <div className="grid g-main section">
        <Card flush title="Sync history and reconciliation" sub="Every row read is accounted for: accepted, replayed, historical, held conflict or rejected">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Run</th><th>State</th><th className="num">Pages</th><th className="num">Read</th><th style={{ minWidth: 220 }}>Dispositions</th><th>Reconciles</th></tr></thead>
            <tbody>{jobs.map((j: any) => (
              <tr key={j.id}><th scope="row"><Link href={`/integrations/jobs/${j.id}`}>{fmtDate(j.created_at, true)}</Link><span className="cell-sub">{j.trigger}{j.retries ? ` · ${j.retries} retries` : ""}</span></th>
                <td><StateBadge state={j.state} />{j.error_code && <span className="cell-sub">{j.error_code.replace(/_/g, " ").toLowerCase()}</span>}</td>
                <td className="num">{j.pages}</td><td className="num">{fmtNum(j.counts.seen)}</td>
                <td><StackedBar label="Dispositions" segments={segments(j.counts)} /></td>
                <td>{j.reconciles ? <span className="small" style={{ color: "#0f9d8a" }}>✓ balanced</span> : <span className="small" style={{ color: "#e11d48" }}>mismatch</span>}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
        <div className="stack">
          <Card title="Discrepancies retained" sub="Held or rejected rows, by reason">
            {discrepancies.length === 0 ? <p className="small muted" style={{ margin: 0 }}>None recorded.</p> :
              <BarChart label="Discrepancies by reason" height={140} data={discrepancies.map((x: any) => ({ label: x.reason.replace(/_/g, " ").toLowerCase().slice(0, 18), value: x.n, color: x.kind === "rejected" ? "#e11d48" : "#d97706" }))} />}
          </Card>
          <Card title="Credential">
            {c.credential ? <p className="small" style={{ margin: 0 }}>Reference <span className="mono">{c.credential.ref}</span> · {!c.credential.allowed ? "not in the deployment credential allow-list, so it is never resolved" : c.credential.configured ? "allow-listed and resolves in this environment" : "allow-listed but not set in this environment"}. The secret value is never stored, shown, logged or exported.</p>
              : <p className="small muted" style={{ margin: 0 }}>No credential needed for the synthetic adapter.</p>}
          </Card>
          {canManage && <Card title="Actions">
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <form action={runSync}><input type="hidden" name="id" value={c.id} /><button className="btn btn-primary" type="submit"><Icon name="refresh" size={16} /> Sync now</button></form>
              <form action={testConn}><input type="hidden" name="id" value={c.id} /><button className="btn" type="submit"><Icon name="plug" size={16} /> Test connection</button></form>
            </div>
            <p className="small muted" style={{ marginBottom: 0 }}>The test reads bounded metadata only. Syncs read pages after the watermark; nothing is ever written to the source.</p>
          </Card>}
        </div>
      </div>
      {canManage && (
        <Card title="Configuration" sub="Saving creates a new configuration version; stale edits are rejected">
          <form action={configure} className="form"><input type="hidden" name="id" value={c.id} /><input type="hidden" name="v" value={c.version} />
            <div className="grid g4">
              <label className="field">Page size<input name="page_size" type="number" min={10} max={500} defaultValue={c.page_size} /></label>
              <label className="field">Overlap (minutes)<input name="overlap_minutes" type="number" min={0} max={1440} defaultValue={c.overlap_minutes} /></label>
              <label className="field">Max retries<input name="max_retries" type="number" min={0} max={5} defaultValue={c.max_retries} /></label>
              <label className="field">Schedule <span className="hint">Stored; not run automatically in this environment</span><select name="schedule" defaultValue={c.schedule}><option>manual</option><option>hourly</option><option>daily</option></select></label>
            </div>
            {c.provider === "scripted" && <label className="field">Source behaviour<select name="scenario" defaultValue={c.scenario}>{Object.entries(SCENARIO_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>}
            <label className="field">Credential reference <span className="hint">env:NAME only</span><input name="credential_ref" defaultValue={c.credential?.ref ?? ""} pattern="env:[A-Z][A-Z0-9_]{2,63}" /></label>
            <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Field projection (approved fields only; identity fields are required)</legend>
              <div className="grid g4">{fields.map((f) => <label key={f} className="choice"><input type="checkbox" name="field" value={f} defaultChecked={c.fields.includes(f)} disabled={required.includes(f)} /> <span className="mono small">{f}</span></label>)}</div>
              {required.map((f) => <input key={f} type="hidden" name="field" value={f} />)}</fieldset>
            <label className="choice"><input type="checkbox" name="enabled" defaultChecked={c.enabled} /> Enabled</label>
            <button className="btn btn-primary" type="submit">Save configuration</button>
          </form>
        </Card>
      )}
    </>
  );
}
