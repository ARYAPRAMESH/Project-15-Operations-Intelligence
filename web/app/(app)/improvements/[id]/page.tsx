import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { BarChart, StackedBar } from "../../../_components/charts";
import { IV_LABEL, IV_TONE, OUTCOME_STATE, RESULT_LABEL, RESULT_TONE } from "../../../_components/labels";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate, fmtPct } from "../../../_components/ui";

export const metadata = { title: "Improvement" };

async function submitOutcome(formData: FormData) {
  "use server";
  const id = String(formData.get("id")), rev = formData.get("corrects_revision");
  const r = await api(`/api/v1/interventions/${formData.get("intervention_id")}/outcomes`, { json: { note: formData.get("note") || undefined,
    corrects_revision: rev ? Number(rev) : undefined }, headers: { "Idempotency-Key": String(formData.get("key")) } });
  redirect(flash(`/improvements/${id}`, r, rev ? "Correction recorded as a new revision." : "Outcome recorded; it needs approval before publication."));
}
async function approve(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const r = await api(`/api/v1/improvements/${id}/outcomes/${formData.get("revision")}/approve`, { json: {} });
  redirect(flash(`/improvements/${id}`, r, "Outcome approved and published."));
}
async function addGap(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const r = await api(`/api/v1/improvements/${id}/knowledge-gaps`, { json: { observed_failure: formData.get("observed_failure"), owner_team: formData.get("owner_team") } });
  redirect(flash(`/improvements/${id}`, r, "Knowledge gap recorded."));
}

const PCOLOR: Record<string, string> = { P1: "#e11d48", P2: "#d97706", P3: "#2563eb", P4: "#94a3b8" };

export default async function Improvement({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/improvements/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Continuous improvement" title="Improvement" /><Unavailable error={res.error} /></>;
  const { improvement: i, plan, policy, comparison: c, outcomes, effective, knowledge_gaps: gaps, teams, can_manage, can_approve } = res.data;
  // Traceability back to the management decision and the finding revision it was made on (existing intervention endpoint).
  const ivRes = await load(`/api/v1/interventions/${i.intervention_id}`);
  const iv = ivRes.ok ? ivRes.data.intervention : null;
  const key = crypto.randomUUID();
  const W = ({ w, name }: { w: any; name: string }) => (
    <div><b className="small">{name}</b> <span className="small muted">{fmtDate(w.start)} – {fmtDate(w.end)}</span>
      <div style={{ fontSize: "1.6rem", fontWeight: 700 }}>{w.rate === null ? "—" : fmtPct(w.rate)}</div>
      <div className="small"><b>{w.numerator}</b> of <b>{w.eligible}</b> eligible records{Object.keys(w.excluded).length > 0 && <span className="muted"> · excluded {Object.entries(w.excluded).map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`).join(", ")}</span>}</div>
      <div style={{ marginTop: ".5rem" }}>{w.eligible === 0
        ? <p className="small muted" style={{ margin: 0 }}>Priority mix: no eligible records in this window (missing, not zero).</p>
        : <StackedBar label={`${name} priority mix`} segments={Object.entries(w.priority_mix).map(([p, v]) => ({ label: p, value: Math.round(Number(v) * 100), color: PCOLOR[p] }))} unit="%" />}</div>
    </div>
  );
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/improvements">Improvement register</Link> / {i.offering}</nav>
      <PageHeader eyebrow={`Improvement · ${i.offering}`} title={i.title}>
        {i.hypothesis && <>Expected: {i.hypothesis} · </>}Intervention <Link href={`/interventions/${i.intervention_id}`}>“{i.intervention_title}”</Link> owned by {i.owner_team}
        {i.recurrence_label && <> · recurring issue <Link href={`/improvement/${i.recurrence_id}`}>“{i.recurrence_label}”</Link> ({i.recurrence_members} records)</>}
      </PageHeader>
      <Flash searchParams={searchParams} />
      <ol className="provenance four section" aria-label="From finding to outcome">
        <li><span className="small muted">1 · Reviewed finding</span>{iv ? <Link href={`/findings/${iv.finding_id}`}><b>{iv.finding_title}</b></Link> : <b>Finding</b>}<span className="small">{iv ? `Accepted at revision ${iv.finding_revision}` : "Not visible to you"}</span></li>
        <li><span className="small muted">2 · Management decision</span><b>Approved{iv ? ` by ${iv.decided_by}` : ""}</b><span className="small">{iv ? fmtDate(iv.decided_at) : "—"}</span></li>
        <li><span className="small muted">3 · Intervention</span><Link href={`/interventions/${i.intervention_id}`}><b>{i.intervention_title}</b></Link><span className="small">Work: {IV_LABEL[i.intervention_status] ?? i.intervention_status}</span></li>
        <li className="current"><span className="small muted">4 · Outcome</span><b>{effective ? RESULT_LABEL[effective.result] ?? effective.result : "Not measured yet"}</b><span className="small">{effective ? OUTCOME_STATE[effective.state] : "Completion alone is not improvement"}</span></li>
      </ol>
      <div className="grid g2 section">
        <Card title="1 · Work done?" sub="Execution status of the intervention">
          <div style={{ display: "flex", alignItems: "center", gap: ".8rem" }}><Badge tone={IV_TONE[i.intervention_status]}>{IV_LABEL[i.intervention_status]}</Badge>
            <span className="small muted">Due {fmtDate(i.due_at)} · outcome review {fmtDate(i.review_at)}</span></div>
        </Card>
        <Card title="2 · Did the measure change?" sub="Measured effect — separate from completion">
          <div style={{ display: "flex", alignItems: "center", gap: ".8rem" }}>
            {effective ? <><Badge tone={RESULT_TONE[effective.result]}>{RESULT_LABEL[effective.result]}</Badge><span className="small muted">revision {effective.revision} · {OUTCOME_STATE[effective.state]}</span></>
              : <><Badge tone="neutral">Not measured yet</Badge><span className="small muted">Live preview: {RESULT_LABEL[c.result].toLowerCase()}</span></>}
          </div>
        </Card>
      </div>
      <div className="alert alert-info section"><Icon name="info" /><div>{c.causality}</div></div>
      <div className="grid g-main section">
        <Card title={`${c.metric_label} · before and after`} sub={`Change took effect ${fmtDate(c.change_at)} · lower is better · frozen at policy v${policy.frozen_version}`}>
          <BarChart label={`${c.metric_label} before and after`} height={180} format={(v) => `${Math.round(v * 100)}%`}
            data={[{ label: `Before · n=${c.before.eligible}`, value: c.before.rate, color: "#94a3b8" }, { label: `After · n=${c.after.eligible}`, value: c.after.rate, color: RESULT_TONE[c.result] === "ok" ? "#0f9d8a" : RESULT_TONE[c.result] === "bad" ? "#e11d48" : "#d97706" }]} />
          <div className="grid g2" style={{ marginTop: ".8rem" }}><W w={c.before} name="Before" /><W w={c.after} name="After" /></div>
          <p className="small" style={{ marginBottom: 0 }}>Change: <b>{c.delta === null ? "—" : `${c.delta > 0 ? "+" : ""}${(c.delta * 100).toFixed(1)} points`}</b> · priority mix shift {c.mix_shift === null ? "—" : `${Math.round(c.mix_shift * 100)} points`} ·
            {" "}<Badge tone={RESULT_TONE[c.result]}>{RESULT_LABEL[c.result]}</Badge></p>
        </Card>
        <div className="stack">
          <Card title="Limitations" sub={c.reasons.length ? "Why this comparison is not conclusive" : "No validity problems detected"}>
            {c.reasons.length === 0 ? <p className="small muted" style={{ margin: 0 }}>Samples, event coverage and case mix meet the frozen criteria.</p> :
              <ul className="list">{c.reasons.map((r: any) => <li key={r.code}><span className="small"><Icon name="alert" size={14} /> {r.message}</span></li>)}</ul>}
          </Card>
          <Card title="Frozen plan" sub={`Frozen ${fmtDate(plan.frozen_at, true)}`}>
            <dl className="kv">
              <dt>Policy</dt><dd>v{policy.frozen_version} {policy.compatible ? <Badge tone="ok">current criteria match</Badge> : <Badge tone="warn">current v{policy.current_version} differs</Badge>}</dd>
              <dt>Windows</dt><dd>{plan.criteria.outcome_before_days} days before · {plan.criteria.outcome_after_days} days after</dd>
              <dt>Minimum sample</dt><dd>{plan.criteria.outcome_min_sample} per window</dd>
              <dt>Eligible</dt><dd>{plan.criteria.outcome_eligible_priorities.join(", ")}{plan.criteria.outcome_require_event_coverage ? " with event history" : ""}</dd>
              <dt>Validity</dt><dd className="small">coverage ≥ {Math.round(plan.criteria.outcome_min_coverage_share * 100)}% · mix shift ≤ {Math.round(plan.criteria.outcome_max_mix_shift * 100)} pts · material change ≥ {Math.round(plan.criteria.outcome_min_effect * 100)} pts</dd>
            </dl>
          </Card>
        </div>
      </div>
      <div className="grid g-main">
        <Card title="Outcome revisions" sub="One effective result; corrections supersede, approvals publish">
          {outcomes.length === 0 ? <p className="small muted">No outcome recorded yet.{i.intervention_status !== "completed" && " An outcome can be recorded once the intervention is completed."}</p> : (
            <ol className="timeline">{outcomes.map((o: any) => (
              <li key={o.revision} className={o.state === "superseded" ? "past" : ""}><b>r{o.revision}</b> <Badge tone={RESULT_TONE[o.result]}>{RESULT_LABEL[o.result]}</Badge> <Badge tone={o.state === "approved" ? "ok" : o.state === "submitted" ? "info" : "neutral"}>{OUTCOME_STATE[o.state]}</Badge>
                <div className="small muted">Submitted by {o.submitted_by} · {fmtDate(o.submitted_at, true)}{o.approved_by ? ` · approved by ${o.approved_by}` : ""}{o.supersedes ? ` · corrects r${o.supersedes}` : ""}</div>
                <div className="small">{o.comparison.before.numerator}/{o.comparison.before.eligible} → {o.comparison.after.numerator}/{o.comparison.after.eligible}{o.note ? ` · “${o.note}”` : ""}</div>
                {o.state === "submitted" && can_approve && <form action={approve} style={{ marginTop: ".4rem" }}><input type="hidden" name="id" value={i.id} /><input type="hidden" name="revision" value={o.revision} /><button className="btn btn-sm btn-primary" type="submit">Approve and publish r{o.revision}</button></form>}
              </li>))}</ol>
          )}
          {can_manage && i.intervention_status === "completed" && (
            <form action={submitOutcome} className="form" style={{ marginTop: ".8rem" }}>
              <input type="hidden" name="id" value={i.id} /><input type="hidden" name="intervention_id" value={i.intervention_id} /><input type="hidden" name="key" value={key} />
              {effective && <input type="hidden" name="corrects_revision" value={effective.revision} />}
              <label className="field">{effective ? `Correction note for r${effective.revision}` : "Note"} {!effective && <span className="hint">Optional</span>}<textarea name="note" rows={2} maxLength={600} required={!!effective} minLength={effective ? 5 : undefined} /></label>
              <button className="btn" type="submit">{effective ? "Record correction" : "Record outcome from the frozen plan"}</button>
            </form>
          )}
        </Card>
        <Card title="Knowledge gaps" sub="Guidance that was missing or wrong">
          {gaps.length === 0 ? <p className="small muted">None recorded.</p> : <ul className="list">{gaps.map((k: any) => <li key={k.id}><span className="small">{k.observed_failure}<span className="cell-sub">{k.owner_team} · {k.created_by}</span></span><Badge tone={k.status === "open" ? "warn" : "ok"}>{k.status}</Badge></li>)}</ul>}
          {can_manage && (
            <form action={addGap} className="form" style={{ marginTop: ".8rem" }}>
              <input type="hidden" name="id" value={i.id} />
              <label className="field">Observed failure<textarea name="observed_failure" rows={2} required minLength={10} maxLength={600} /></label>
              <label className="field">Owner team<select name="owner_team" defaultValue={teams.find((t: any) => t.key === i.offering_key)?.key}>{teams.map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
              <button className="btn btn-sm" type="submit">Add knowledge gap</button>
            </form>
          )}
        </Card>
      </div>
    </>
  );
}
