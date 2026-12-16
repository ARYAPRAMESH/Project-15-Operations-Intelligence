import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load, qs } from "../../../_lib/api";
import { BarChart, StackedBar } from "../../../_components/charts";
import { AutoRefresh } from "../../../_components/refresh";
import { Badge, Card, Empty, Flash, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../../_components/ui";

export const metadata = { title: "Batch preview" };

async function commitBatch(formData: FormData) {
  "use server";
  const id = String(formData.get("batch_id"));
  const result = await api(`/api/v1/intake/batches/${id}/commit`, {
    json: { preview_version: Number(formData.get("preview_version")) },
    headers: { "Idempotency-Key": String(formData.get("request_key")) },
  });
  redirect(flash(`/intake/${id}`, result, "Commit accepted — the worker is applying the batch."));
}

const REASONS: Record<string, string> = {
  MISSING_SOURCE_ID: "Source ID is empty", INVALID_OPENED_AT: "Opened time is not a valid timestamp", UNKNOWN_OFFERING: "Offering is not registered",
  UNMAPPED_STATUS: "Status has no mapping", AFTER_CUTOFF: "Updated after the batch cut-off", FOREIGN_ORGANIZATION: "Row belongs to another organization",
  FORMULA_LIKE_VALUE: "Spreadsheet formula-like value refused", UPDATED_BEFORE_OPENED: "Updated before it was opened", FOREIGN_INSTANCE: "Row names another source instance",
  UNKNOWN_RECORD_TYPE: "Record type is not incident or case", WRONG_RECORD_TYPE: "Record type does not match the profile",
};

export default async function Batch({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const sp = await searchParams;
  const [detail, rows] = await Promise.all([load(`/api/v1/intake/batches/${id}`), load(`/api/v1/intake/batches/${id}/rows${qs({ status: sp.rows, limit: "50", cursor: sp.cursor })}`)]);
  if (!detail.ok) return <><PageHeader eyebrow="Data intake" title="Batch" /><Unavailable error={detail.error} /></>;
  const { batch: b, valid, invalid, reasons, predicted, preview_stale } = detail.data;
  const counts = b.counts ?? {};
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/intake">Data intake</Link> / {b.filename}</nav>
      <PageHeader eyebrow={`${b.profile_name} · profile v${b.profile_version}`} title={b.filename}
        actions={<Badge tone={b.state === "committed" ? "ok" : b.state === "failed" ? "bad" : "info"}>{b.state}</Badge>}>
        Staged by {b.created_by_name ?? "system seed"} on {fmtDate(b.created_at, true)} · cut-off {fmtDate(b.cutoff, true)} · digest <span className="mono">{b.digest.slice(0, 12)}</span>
      </PageHeader>
      <Flash searchParams={Promise.resolve(sp)} />
      <AutoRefresh active={b.state === "committing"} />
      <div className="grid g4 section">
        <Kpi label="Rows in file" value={fmtNum(b.row_count)} icon="file" foot="Header excluded" />
        <Kpi label="Valid rows" value={fmtNum(valid)} icon="check" tone="teal" foot="Passed mapping and validation" />
        <Kpi label="Invalid rows" value={fmtNum(invalid)} icon="alert" tone="rose" foot="Rejected with a reason on commit" />
        <Kpi label="Reconciliation" value={b.state === "committed" ? (Object.values(counts).reduce((a: number, v) => a + (v as number), 0) === b.row_count ? "Balanced" : "Mismatch") : "Pending"} icon="target" tone="violet"
          foot={b.state === "committed" ? `Committed ${fmtDate(b.committed_at, true)}` : "Totals reconcile after commit"} />
      </div>
      <div className="grid g-main">
        <div className="stack">
          {b.state === "staged" && (
            <Card title="Preview — what committing will do" sub="Predicted against the current accepted records">
              {preview_stale ? <div className="alert alert-warn">The import profile changed after this file was staged. Upload the file again to preview it with the current mapping.</div> : (
                <>
                  <StackedBar label="Predicted row outcomes" segments={[
                    { label: "New", value: predicted?.new ?? 0, color: "#2563eb" }, { label: "Newer version", value: predicted?.update ?? 0, color: "#0f9d8a" },
                    { label: "Same version", value: predicted?.same_version ?? predicted?.replay ?? 0, color: "#d97706" }, { label: "Older version", value: predicted?.older ?? 0, color: "#7c3aed" },
                    { label: "Invalid", value: invalid, color: "#e11d48" }]} />
                  <p className="small muted">Same-version rows are either exact replays (ignored) or contradictions that will be held for review without changing the accepted record.
                    Older versions are kept as history only.</p>
                  <form action={commitBatch} className="actions">
                    <input type="hidden" name="batch_id" value={b.id} /><input type="hidden" name="preview_version" value={b.preview_version} />
                    <input type="hidden" name="request_key" value={`ui-${b.id}-${b.preview_version}`} />
                    <button className="btn btn-primary" type="submit">Commit {fmtNum(valid)} valid rows</button>
                    <span className="small muted">Safe to press twice — the commit is idempotent.</span>
                  </form>
                </>
              )}
            </Card>
          )}
          {b.state === "committed" && (
            <Card title="Committed outcome" sub="Every input row has exactly one disposition">
              <BarChart label="Committed row dispositions" height={170} format={(v) => fmtNum(v)}
                data={[["accepted", "#0f9d8a"], ["replayed", "#64748b"], ["historical", "#7c3aed"], ["conflicting", "#d97706"], ["rejected", "#e11d48"]].map(([k, c]) => ({ label: k, value: counts[k] ?? 0, color: c }))} />
            </Card>
          )}
          <Card flush title="Rows" sub="Line numbers refer to the uploaded file"
            action={<nav className="tabs" aria-label="Row filter">{[["", "All"], ["valid", "Valid"], ["invalid", "Invalid"], ...(b.state === "committed" ? [["conflicting", "Held"], ["historical", "History"]] : [])].map(([k, l]) =>
              <Link key={k} href={`/intake/${id}${qs({ rows: k })}`} aria-current={(sp.rows ?? "") === k ? "page" : undefined}>{l}</Link>)}</nav>}>
            {!rows.ok || rows.data.items.length === 0 ? <Empty title="No rows in this view" icon="list" /> : (
              <div className="table-wrap"><table className="data">
                <thead><tr><th className="num">Line</th><th>Source ID</th><th>Offering</th><th>Status</th><th>Updated</th><th>Result</th></tr></thead>
                <tbody>{rows.data.items.map((r: any) => (
                  <tr key={r.line_ref}>
                    <td className="num mono">{r.line_ref}</td>
                    <td className="mono">{r.mapped?.source_id ?? r.raw.source_id ?? "—"}</td>
                    <td>{r.mapped?.offering_key ?? r.raw.offering ?? "—"}</td>
                    <td>{r.mapped?.status ? r.mapped.status.replace(/_/g, " ") : r.raw.status ?? r.raw.event_type ?? "—"}</td>
                    <td className="nowrap small">{r.mapped?.source_updated_at ? fmtDate(r.mapped.source_updated_at, true) : r.mapped?.event_at ? fmtDate(r.mapped.event_at, true) : "—"}</td>
                    <td>{r.status === "invalid" ? <><Badge tone="bad">rejected</Badge><span className="cell-sub">{REASONS[r.reason] ?? r.reason}</span></> :
                      r.disposition ? <Badge tone={r.disposition === "accepted" ? "ok" : r.disposition === "conflicting" ? "warn" : "neutral"}>{r.disposition === "conflicting" ? "held conflict" : r.disposition}</Badge> : <Badge tone="info">valid</Badge>}
                      {r.record_id && <span className="cell-sub"><Link href={`/work-items/${r.record_id}`}>Open record</Link></span>}</td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
            {rows.ok && rows.data.next_cursor && <div className="actions" style={{ padding: ".75rem 1rem" }}><Link className="btn" href={`/intake/${id}${qs({ rows: sp.rows, cursor: rows.data.next_cursor })}`}>Next 50 rows</Link></div>}
          </Card>
        </div>
        <Card title="Rejection reasons" sub="Why invalid rows will not be applied">
          {reasons.length === 0 ? <Empty title="No invalid rows" icon="check">Every row passed validation.</Empty> : (
            <ul className="list">{reasons.map((r: any) => <li key={r.reason}><span>{REASONS[r.reason] ?? r.reason}<span className="cell-sub mono">{r.reason}</span></span><Badge tone="bad">{r.n}</Badge></li>)}</ul>
          )}
        </Card>
      </div>
    </>
  );
}
