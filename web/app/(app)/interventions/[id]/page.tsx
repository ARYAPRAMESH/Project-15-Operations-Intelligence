import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { IV_LABEL, IV_TONE } from "../../../_components/labels";
import { Lifecycle } from "../../../_components/lifecycle";
import { StaleNotice } from "../../../_components/stale";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Intervention" };

async function move(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const result = await api(`/api/v1/interventions/${id}/transitions`, { json: { to: formData.get("to"), reason: formData.get("reason"), expected_version: Number(formData.get("expected_version")) } });
  redirect(flash(`/interventions/${id}`, result, `Status changed to ${IV_LABEL[String(formData.get("to"))]}.`));
}

async function reassign(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const day = (v: FormDataEntryValue | null) => (v ? `${v}T17:00:00Z` : undefined);
  const result = await api(`/api/v1/interventions/${id}/assignment`, { json: { owner_team: formData.get("owner_team"), owner: formData.get("owner") || undefined,
    due_at: day(formData.get("due_at")), review_at: day(formData.get("review_at")), reason: formData.get("reason"), expected_version: Number(formData.get("expected_version")) } });
  redirect(flash(`/interventions/${id}`, result, "Assignment updated."));
}

const ACTION: Record<string, string> = { in_progress: "Start or resume work", blocked: "Mark blocked", escalated: "Escalate", completed: "Mark completed", cancelled: "Cancel intervention" };

export default async function Intervention({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/interventions/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Intervention" title="Intervention" /><Unavailable error={res.error} /></>;
  const { intervention: i, transitions, allowed, terminal, can_assign, teams } = res.data;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/interventions">Interventions</Link> / {i.offering}</nav>
      <PageHeader eyebrow={`Intervention · ${i.offering}`} title={i.title} actions={<><Badge tone={IV_TONE[i.status]}>{IV_LABEL[i.status]}</Badge> <Badge tone="neutral">Version {i.version}</Badge></>}>
        Approved by {i.decided_by} on {fmtDate(i.decided_at, true)} from <Link href={`/findings/${i.finding_id}`}>“{i.finding_title}”</Link> (revision {i.finding_revision}).
      </PageHeader>
      <StaleNotice searchParams={searchParams} what="intervention" href={`/interventions/${id}`} />
      <Flash searchParams={searchParams.then((sp) => (sp.error?.startsWith("STALE") ? {} : sp))} />
      {terminal && <div className="alert alert-info section"><Icon name="shield" /><div>This intervention is <b>{IV_LABEL[i.status].toLowerCase()}</b>, which is terminal. Reopening is outside the approved scope; its record is read-only.</div></div>}
      <div className="grid g-main">
        <div className="stack">
          <Card title="Lifecycle"><Lifecycle status={i.status} /></Card>
          <Card title="Ownership and dates">
            <dl className="kv">
              <dt>Responsible team</dt><dd>{i.owner_team_name}</dd><dt>Named owner</dt><dd>{i.owner_name ?? "Team-owned"}</dd>
              <dt>Due</dt><dd>{fmtDate(i.due_at)}</dd><dt>Outcome review</dt><dd>{fmtDate(i.review_at)}</dd>
              <dt>Blocker</dt><dd>{i.blocker ?? "—"}</dd><dt>Decision reason</dt><dd>{i.decision_reason}</dd>
              {i.description && <><dt>Details</dt><dd>{i.description}</dd></>}
            </dl>
          </Card>
          <Card title="History" sub="Every change with its actor and reason — append-only">
            <ol className="timeline">{transitions.map((t: any) => (
              <li key={t.version}><b>v{t.version}</b> {t.kind === "assignment" ? <Badge tone="info">reassigned</Badge> : <><Badge tone={IV_TONE[t.to_status]}>{IV_LABEL[t.to_status]}</Badge>{t.from_status && <span className="small muted"> from {IV_LABEL[t.from_status]}</span>}</>}
                <div className="small muted">{t.actor} · {fmtDate(t.at, true)}</div><div className="small">“{t.reason}”</div></li>
            ))}</ol>
          </Card>
        </div>
        <div className="stack">
          {allowed.length > 0 ? (
            <Card title="Change status" sub={`Applies to version ${i.version}`}>
              <form action={move} className="form">
                <input type="hidden" name="id" value={i.id} /><input type="hidden" name="expected_version" value={i.version} />
                <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Next status</legend>
                  {allowed.map((s: string, n: number) => <label key={s} className="choice"><input type="radio" name="to" value={s} defaultChecked={n === 0} required /> {ACTION[s]}</label>)}
                </fieldset>
                <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} placeholder="What changed? For a blocker, describe it." /></label>
                <button className="btn btn-primary" type="submit">Update status</button>
              </form>
            </Card>
          ) : !terminal && <Card title="Change status"><p className="small muted" style={{ margin: 0 }}>Your role can view this intervention but not change it.</p></Card>}
          {can_assign && (
            <Card title="Reassign" sub="Owner must be active and in scope">
              <form action={reassign} className="form">
                <input type="hidden" name="id" value={i.id} /><input type="hidden" name="expected_version" value={i.version} />
                <label className="field">Responsible team<select name="owner_team" defaultValue={i.owner_team}>{teams.map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
                <label className="field">Named owner (subject) <span className="hint">Optional</span><input name="owner" defaultValue={i.owner_subject ?? ""} /></label>
                <div className="grid g2">
                  <label className="field">Due<input type="date" name="due_at" defaultValue={i.due_at.slice(0, 10)} /></label>
                  <label className="field">Review<input type="date" name="review_at" defaultValue={i.review_at.slice(0, 10)} /></label>
                </div>
                <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} /></label>
                <button className="btn" type="submit">Save assignment</button>
              </form>
            </Card>
          )}
          <Card title="Outcome review"><p className="small muted" style={{ margin: 0 }}><Icon name="target" size={14} /> The outcome review date ({fmtDate(i.review_at)}) is recorded with this intervention. Measuring the outcome is not part of this phase; no result is shown or implied here.</p></Card>
        </div>
      </div>
    </>
  );
}
