import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { PUB_HELP, PubBadge } from "../../../_components/publication";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Publication" };

const back = (id: string, r: any, ok: string) => {
  const code = !r.ok ? r.error?.code : null;
  return code && PUB_HELP[code] ? `/publications/${id}?error=${code}&msg=${encodeURIComponent(PUB_HELP[code])}` : flash(`/publications/${id}`, r, ok);
};
async function approve(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api(`/api/v1/publication/intents/${id}/approvals`, { method: "POST", json: { intent_version: Number(f.get("v")), payload_hash: f.get("hash"),
    target_id: f.get("target"), expires_in_hours: Number(f.get("hours")) } });
  redirect(back(id, r, "Approved for this exact content and target. It is revalidated again when sent."));
}
async function revoke(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api(`/api/v1/publication/intents/${id}/revoke`, { method: "POST", json: { reason: f.get("reason") } });
  redirect(back(id, r, "Approval revoked. Nothing further can be sent under it."));
}
async function dispatch(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const r = await api(`/api/v1/publication/intents/${id}/dispatch`, { method: "POST", json: { intent_version: Number(f.get("v")) }, headers: { "Idempotency-Key": String(f.get("key")) } });
  redirect(back(id, r, "Dispatch queued. The worker revalidates the approval before sending."));
}
async function reconcile(f: FormData) {
  "use server";
  const id = String(f.get("id"));
  const method = String(f.get("method"));
  const r = await api<any>(`/api/v1/publication/intents/${id}/reconcile`, { method: "POST", json: method === "manual"
    ? { method, outcome: f.get("outcome"), evidence_inspected: f.get("evidence_inspected"), note: f.get("note"), source_id: f.get("source_id") || null } : { method } });
  redirect(back(id, r, r.ok ? `Reconciliation recorded: ${r.data.outcome.replace(/_/g, " ")}.` : ""));
}

export default async function Publication({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const [r, at] = await Promise.all([load(`/api/v1/publication/intents/${id}`), load(`/api/v1/publication/intents/${id}/attempts`)]);
  if (!r.ok) return <><PageHeader eyebrow="Governed publications" title="Publication" /><Unavailable error={r.error} /></>;
  if (!at.ok) return <><PageHeader eyebrow="Governed publications" title="Publication" /><Unavailable error={at.error} /></>;
  const p = r.data;
  const a = p.approval;
  const attempts: any[] = at.data.attempts;
  const receipts: any[] = at.data.receipts;
  const last = attempts[attempts.length - 1];
  const canSend = p.can_dispatch && p.enabled && p.status === "approved" && a?.state === "valid";
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/integrations">Integration centre</Link> / <Link href="/publications">Governed publications</Link> / {p.target_id}</nav>
      <PageHeader eyebrow={`Add work note · ${p.connection_name}`} title={`Work note for ${p.target_id}`} actions={<PubBadge state={p.status} />}>
        For intervention <Link href={`/interventions/${p.intervention_id}`}>{p.intervention_title}</Link> · requested by {p.requested_by_name} on {fmtDate(p.created_at, true)} · version {p.version}
      </PageHeader>
      <Flash searchParams={searchParams} />
      {!p.enabled && <div className="alert alert-warn section" role="status"><Icon name="shield" /><div><b>Publication is disabled in this deployment.</b> Nothing can be sent or reconciled; the record stays readable and the approval can be revoked.</div></div>}
      {p.status === "unknown" && <div className="alert alert-bad section" role="alert"><Icon name="alert" /><div><b>Result unknown. This is not a success.</b> {PUB_HELP[last?.error_code] ?? ""} Reconcile below before any further dispatch.</div></div>}
      {p.status === "attested" && <div className="alert alert-warn section" role="status"><Icon name="shield" /><div><b>Attested, not machine-verified.</b> An independent approver recorded that the note is at the target because it could not be read back. See the evidence below.</div></div>}
      {p.eligibility && ["awaiting_approval", "approved"].includes(p.status) && <div className="alert alert-warn section" role="status"><Icon name="alert" /><div><b>Not eligible to send now</b> — {PUB_HELP[p.eligibility] ?? p.eligibility}</div></div>}
      {last?.state === "blocked" && p.status !== "unknown" && <div className="alert alert-warn section" role="status"><Icon name="alert" /><div><b>Last attempt blocked, nothing sent</b> — {PUB_HELP[last.error_code] ?? last.error_code}</div></div>}
      <div className="grid g-main section">
        <Card title="Exact payload under approval" sub={<>Canonical SHA-256 <span className="mono" style={{ wordBreak: "break-all" }}>{p.canonical_payload_hash}</span></>}>
          <dl className="small" style={{ margin: 0, display: "grid", gridTemplateColumns: "max-content 1fr", gap: "4px 14px" }}>
            <dt className="muted">Action</dt><dd style={{ margin: 0 }}>Add work note (only permitted action)</dd>
            <dt className="muted">Target</dt><dd style={{ margin: 0 }}><span className="mono">{p.payload.target.table} / {p.target_id}</span></dd>
            <dt className="muted">Connection</dt><dd style={{ margin: 0 }}>{p.connection_name} · <Badge tone="synthetic">synthetic</Badge> · credential <span className="mono">{p.credential_ref}</span> · configuration v{p.connection_version}</dd>
            <dt className="muted">Effect key</dt><dd style={{ margin: 0 }}><span className="mono">{p.effect_key.slice(0, 24)}…</span> (the target stores it, so a resend cannot create a second note)</dd>
          </dl>
          <pre className="mono small" style={{ whiteSpace: "pre-wrap", background: "var(--surface-2, #f6f7f9)", padding: 12, borderRadius: 8, marginBottom: 0 }}>{JSON.stringify(p.payload, null, 2)}</pre>
        </Card>
        <div className="stack">
          <Card title="Approval" sub={`Policy ${a?.policy_version ?? "publication-v1"}`}>
            {a ? <p className="small" style={{ margin: 0 }}><Badge tone={a.state === "valid" ? "ok" : "expired"}>{a.state === "valid" ? "Valid" : "Expired"}</Badge> Approved by <b>{a.approved_by_name}</b> on {fmtDate(a.approved_at, true)} for version {a.intent_version}; expires <b>{fmtDate(a.expires_at, true)}</b>. Bound to this payload hash, target, credential and connection version.</p>
              : <p className="small muted" style={{ margin: 0 }}>{p.status === "revoked" ? "Revoked." : "Not approved."}</p>}
            {p.approvals.filter((x: any) => x.revoked_at).map((x: any) => <p key={x.id} className="small" style={{ marginBottom: 0 }}><Badge tone="revoked">Revoked</Badge> {fmtDate(x.revoked_at, true)} by {x.revoked_by_name}: {x.revoke_reason}</p>)}
            {p.can_approve && p.enabled && p.status === "awaiting_approval" && (
              <form action={approve} className="form" style={{ marginTop: 10 }}>
                <input type="hidden" name="id" value={p.id} /><input type="hidden" name="v" value={p.version} /><input type="hidden" name="hash" value={p.canonical_payload_hash} /><input type="hidden" name="target" value={p.target_id} />
                <label className="field">Approval expires after<select name="hours" defaultValue="24"><option value="4">4 hours</option><option value="24">24 hours</option><option value="72">72 hours</option></select></label>
                <button className="btn btn-primary" type="submit">Approve this exact note and target</button>
              </form>)}
            {!p.can_approve && p.status === "awaiting_approval" && <p className="small muted" style={{ marginBottom: 0 }}>Approval needs a second person with approval authority; the requester cannot approve.</p>}
            {(p.can_approve || p.can_request) && ["awaiting_approval", "approved", "dispatching", "failed"].includes(p.status) && (
              <form action={revoke} className="form" style={{ marginTop: 10 }}>
                <input type="hidden" name="id" value={p.id} />
                <label className="field">Reason for revoking<input name="reason" required minLength={5} maxLength={300} /></label>
                <button className="btn" type="submit">Revoke</button>
              </form>)}
          </Card>
          {p.can_request && !p.can_dispatch && p.status === "approved" && <Card title="Send"><p className="small muted" style={{ margin: 0 }}>You approved this publication, so another authorized person must send it.</p></Card>}
          {canSend && <Card title="Send">
            <form action={dispatch}><input type="hidden" name="id" value={p.id} /><input type="hidden" name="v" value={p.version} /><input type="hidden" name="key" value={`ui-${p.id}-${attempts.length}`} />
              <button className="btn btn-primary" type="submit"><Icon name="upload" size={16} /> Send to synthetic target</button></form>
            <p className="small muted" style={{ marginBottom: 0 }}>The approver cannot send. Approval, content, target, credential and policy are checked again immediately before the write.</p>
          </Card>}
          {p.status === "unknown" && p.enabled && <Card title="Reconcile unknown result">
            {p.can_request && <form action={reconcile}><input type="hidden" name="id" value={p.id} /><input type="hidden" name="method" value="read_back" />
              <button className="btn btn-primary" type="submit"><Icon name="search" size={16} /> Read back from target</button></form>}
            {p.can_attest && <form action={reconcile} className="form" style={{ marginTop: 10 }}>
              <input type="hidden" name="id" value={p.id} /><input type="hidden" name="method" value="manual" />
              <p className="small muted" style={{ margin: 0 }}>Only when the target cannot be read back. Recorded as your attestation, never as machine-verified evidence.</p>
              <label className="field">Attestation<select name="outcome"><option value="present">Note is present at the target</option><option value="absent">Note is not at the target</option></select></label>
              <label className="field">Evidence inspected<input name="evidence_inspected" required minLength={5} maxLength={300} placeholder="e.g. ticket activity stream" /></label>
              <label className="field">Target reference observed <span className="hint">Required if present</span><input name="source_id" maxLength={80} /></label>
              <label className="field">Explanation<input name="note" required minLength={10} maxLength={300} /></label>
              <button className="btn" type="submit">Record independent attestation</button>
            </form>}
          </Card>}
        </div>
      </div>
      <Card flush title="Execution log" sub="Every attempt and reconciliation, oldest first">
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Attempt</th><th>State</th><th>Detail</th><th>Fence</th><th>Source reference</th></tr></thead>
          <tbody>{attempts.length === 0 ? <tr><td colSpan={5} className="muted small">No dispatch attempts.</td></tr> : attempts.map((x) => (
            <tr key={x.id}><th scope="row">{fmtDate(x.created_at, true)}<span className="cell-sub">{x.requested_by_name}</span></th>
              <td><PubBadge state={x.state} /></td><td className="small">{x.error_code ? (PUB_HELP[x.error_code] ?? x.error_code) : x.state === "succeeded" ? "Acknowledged and read back" : x.state === "attested" ? "Attested by independent check" : "—"}</td>
              <td className="num">{x.fence ?? "—"}</td><td className="mono small">{x.source_ref ?? "—"}</td></tr>))}</tbody>
        </table></div>
        {receipts.length > 0 && <div className="table-wrap"><table className="data">
          <thead><tr><th>Reconciliation</th><th>Method</th><th>Outcome</th><th>Evidence</th></tr></thead>
          <tbody>{receipts.map((x, i) => (
            <tr key={i}><th scope="row">{fmtDate(x.verified_at, true)}<span className="cell-sub">{x.verified_by_name ?? "worker"}</span></th><td>{x.method === "manual" ? "human attestation" : x.method === "read_back" ? "machine read-back" : x.method.replace(/_/g, " ")}</td>
              <td><Badge tone={x.outcome === "verified" ? "ok" : x.outcome.startsWith("attested") ? "violet" : x.outcome === "absent" ? "warn" : "bad"}>{x.outcome.replace(/_/g, " ")}</Badge></td>
              <td className="small">{x.observed_digest ? <>observed digest {x.observed_digest === x.expected_digest ? "matches" : "differs from"} the approved hash</> : (x.method === "manual" ? `${x.evidence_inspected}: ${x.note}` : "not present at target")}{x.source_id ? <> · <span className="mono">{x.source_id}</span></> : null}</td></tr>))}</tbody>
        </table></div>}
      </Card>
    </>
  );
}
