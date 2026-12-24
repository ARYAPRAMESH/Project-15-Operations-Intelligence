import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { DECISION_LABEL, DSTATE_LABEL } from "../../../_components/labels";
import { StaleNotice } from "../../../_components/stale";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate, fmtPct } from "../../../_components/ui";

export const metadata = { title: "Decide on finding" };
const day = (v: FormDataEntryValue | null) => (v ? `${v}T17:00:00Z` : undefined);

async function decideAction(formData: FormData) {
  "use server";
  const id = String(formData.get("id")), kind = String(formData.get("kind"));
  const body: Record<string, unknown> = { kind, reason: formData.get("reason"), expected_revision: Number(formData.get("expected_revision")) };
  if (kind === "approve") body.intervention = { title: formData.get("title"), description: formData.get("description") || undefined, owner_team: formData.get("owner_team"),
    owner: formData.get("owner") || undefined, due_at: day(formData.get("due_at")), review_at: day(formData.get("review_at")) };
  if (kind === "delegate") body.delegate_to = formData.get("delegate_to");
  if (kind === "defer") body.defer_until = day(formData.get("defer_until"));
  const result = await api<any>(`/api/v1/findings/${id}/decisions`, { json: body, headers: { "Idempotency-Key": String(formData.get("key")) } });
  if (result.ok && result.data.intervention_id) redirect(`/interventions/${result.data.intervention_id}?ok=${encodeURIComponent("Approved — intervention created.")}`);
  redirect(flash(`/decisions/${id}`, result, `Decision recorded: ${DECISION_LABEL[kind] ?? kind}.`));
}

/* A deterministic ratio from the run's pinned baseline: unavailable (insufficient sample) is n/a, never 0. */
const ratio = (r: any) => (r == null ? "—" : r.value == null ? `n/a (${r.numerator ?? 0} of ${r.denominator ?? 0})` : `${fmtPct(r.value)} (${r.numerator} of ${r.denominator})`);

const plusDays = (n: number) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);

export default async function Decide({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/findings/${id}/decision-context`);
  if (!res.ok) return <><PageHeader eyebrow="Management decisions" title="Decide on finding" /><Unavailable error={res.error} /></>;
  const { finding: f, content: c, decisions, teams, delegates, owners, actionable } = res.data;
  // Historical context of the finding: the investigation's cut-off, policy version, profile and deterministic baseline.
  const ctx = f.run_id ? await load(`/api/v1/investigations/${f.run_id}`) : null;
  const run = ctx?.ok ? ctx.data.run : null;
  const key = crypto.randomUUID();
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/decisions">Decision inbox</Link> / {f.offering}</nav>
      <PageHeader eyebrow={`Decision · ${f.offering}`} title={c.title}
        actions={<><Badge tone="ok">Finding accepted</Badge> <Badge tone="neutral">Revision {f.current_revision}</Badge> <Badge tone="warn">{DSTATE_LABEL[f.decision_state]}</Badge></>}>
        You are deciding on revision {f.current_revision}. <Link href={`/findings/${f.id}`}>Open the full finding and its evidence</Link>
      </PageHeader>
      <StaleNotice searchParams={searchParams} what="finding" href={`/decisions/${id}`} />
      <Flash searchParams={searchParams.then((sp) => (sp.error?.startsWith("STALE") ? {} : sp))} />
      {f.decision_state === "delegated" && <div className="alert alert-info section"><Icon name="users" /><div>Delegated to <b>{f.delegated_to_name}</b>. Only they can decide now.</div></div>}
      <div className="grid g-main">
        <div className="stack">
          <ol className="provenance" aria-label="From finding to decision">
            <li><span className="small muted">1 · Investigation agent</span><b>AI-drafted finding</b><span className="small">Interpretation grounded in cited records</span></li>
            <li><span className="small muted">2 · Finding reviewer</span><b>Accepted at revision {f.current_revision}</b><span className="small">Human review of the evidence</span></li>
            <li className="current"><span className="small muted">3 · Management</span><b>Management decision</b><span className="small">Accountable human choice; approval creates internal work only</span></li>
          </ol>
          {run && (
            <Card title="Evidence context" sub="The facts this finding was drawn from, fixed at the investigation cut-off">
              <dl className="kv">
                <dt>Data cut-off</dt><dd>{fmtDate(run.cutoff, true)}</dd>
                <dt>Measurement policy</dt><dd>v{run.policy_version}</dd>
                {run.baseline && <><dt>SLA compliance</dt><dd>{ratio(run.baseline.sla_compliance)} <span className="small muted">verified, deterministic</span></dd>
                  <dt>Reassignment rate</dt><dd>{ratio(run.baseline.reassignment_rate)} <span className="small muted">verified, deterministic</span></dd></>}
                <dt>Investigation</dt><dd><Link href={`/investigations/${run.id}`}>{run.provider} · {run.model}</Link>
                  {run.provider === "fixture" && <span className="small muted"> · offline fixture: shows the guardrails and evidence contract, not live model reasoning</span>}</dd>
              </dl>
            </Card>
          )}
          <Card title="What the reviewed finding says" sub="AI-drafted and accepted by a reviewer. It informs this decision; it does not make it">
            <p style={{ marginTop: 0 }}>{c.summary}</p>
            <ul className="list">{c.hypotheses.map((h: any, i: number) => <li key={i}><span className="small"><b>H{i + 1}</b> {h.statement}</span>
              <Badge tone={h.status === "supported" ? "ok" : h.status === "not_supported" ? "neutral" : "info"}>{h.status.replace("_", " ")}</Badge></li>)}</ul>
            <p className="small" style={{ marginBottom: 0 }}><b>Recommendation:</b> {c.recommendation}</p>
            <p className="small muted" style={{ marginBottom: 0 }}><b>Uncertainty:</b> {c.uncertainty}</p>
          </Card>
          {actionable && (
            <Card title="Approve and create an intervention" sub="One intervention per approval; nothing is sent to source systems">
              <form action={decideAction} className="form">
                <input type="hidden" name="id" value={f.id} /><input type="hidden" name="kind" value="approve" />
                <input type="hidden" name="expected_revision" value={f.current_revision} /><input type="hidden" name="key" value={key} />
                <label className="field">Intervention<input name="title" required minLength={5} maxLength={160} defaultValue={c.recommendation.split(".")[0].slice(0, 150)} /></label>
                <label className="field">Details <span className="hint">Optional</span><textarea name="description" rows={2} maxLength={1000} /></label>
                <div className="grid g2">
                  <label className="field">Responsible team<select name="owner_team" required defaultValue={teams.find((t: any) => t.key === f.offering_key)?.key}>{teams.map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
                  <label className="field">Named owner <span className="hint">Optional</span><select name="owner" defaultValue=""><option value="">Team owns it</option>{owners.map((p: any) => <option key={p.subject} value={p.subject}>{p.display_name}</option>)}</select></label>
                  <label className="field">Due date<input type="date" name="due_at" required defaultValue={plusDays(14)} /></label>
                  <label className="field">Outcome review date<input type="date" name="review_at" required defaultValue={plusDays(42)} /></label>
                </div>
                <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} placeholder="Why approve this?" /></label>
                <button className="btn btn-primary" type="submit">Approve and assign</button>
              </form>
            </Card>
          )}
        </div>
        <div className="stack">
          {actionable ? (
            <Card title="Other decisions">
              <form action={decideAction} className="form">
                <input type="hidden" name="id" value={f.id} /><input type="hidden" name="expected_revision" value={f.current_revision} /><input type="hidden" name="key" value={key + "-o"} />
                <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Decision</legend>
                  {[["revise", "Send back for revision"], ["delegate", "Delegate to another manager"], ["defer", "Defer to a later date"], ["reject", "Reject"]].map(([v, l], i) =>
                    <label key={v} className="choice"><input type="radio" name="kind" value={v} defaultChecked={i === 0} required /> {l}</label>)}
                </fieldset>
                <label className="field">Delegate to <span className="hint">For delegation</span><select name="delegate_to" defaultValue="">
                  <option value="">Choose a manager…</option>{delegates.map((p: any) => <option key={p.subject} value={p.subject}>{p.display_name}</option>)}</select></label>
                <label className="field">Defer until <span className="hint">For deferral</span><input type="date" name="defer_until" defaultValue={plusDays(30)} /></label>
                <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} /></label>
                <button className="btn" type="submit">Record decision</button>
              </form>
            </Card>
          ) : <Card title="Decision"><p className="small muted" style={{ margin: 0 }}>No decision can be recorded by you in the current state ({DSTATE_LABEL[f.decision_state]}).</p></Card>}
          <Card title="Decision history" sub="Each entry names the revision it applied to">
            {decisions.length === 0 ? <p className="small muted" style={{ margin: 0 }}>No decisions yet.</p> : (
              <ol className="timeline">{decisions.map((d: any) => (
                <li key={d.id}><b>{DECISION_LABEL[d.kind]}</b> <span className="small muted">on r{d.finding_revision}</span>
                  <div className="small muted">{d.actor} · {fmtDate(d.created_at, true)}{d.delegate_to ? ` · to ${d.delegate_to}` : ""}{d.defer_until ? ` · until ${fmtDate(d.defer_until)}` : ""}</div>
                  <div className="small">“{d.reason}”</div>
                  {d.intervention_id && <Link className="small" href={`/interventions/${d.intervention_id}`}>Intervention →</Link>}</li>
              ))}</ol>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
