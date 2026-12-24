import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../../_lib/api";
import { StaleNotice } from "../../../../_components/stale";
import { Badge, Card, Flash, PageHeader, Unavailable, fmtDate } from "../../../../_components/ui";

export const metadata = { title: "Support request" };
const TONE: Record<string, string> = { requested: "info", approved: "violet", declined: "neutral", completed: "ok", cancelled: "neutral" };
const ACTION: Record<string, string> = { approved: "Approve", declined: "Decline", completed: "Mark completed", cancelled: "Cancel request" };

async function move(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const r = await api(`/api/v1/workforce/support-requests/${id}/transitions`, { json: { to: formData.get("to"), reason: formData.get("reason"), expected_version: Number(formData.get("v")) } });
  redirect(flash(`/workforce/requests/${id}`, r, `Request ${formData.get("to")}.`));
}

export default async function Request({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/workforce/support-requests/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Workforce intelligence" title="Support request" /><Unavailable error={res.error} /></>;
  const { request: q, transitions, allowed, terminal } = res.data;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/workforce/requests">Support requests</Link> / {q.offering}</nav>
      <PageHeader eyebrow={`Support request · ${q.offering}`} title={`${q.kind_label}${q.skill ? ` · ${q.skill}` : ""}`} actions={<><Badge tone={TONE[q.status]}>{q.status}</Badge> <Badge tone="neutral">Version {q.version}</Badge></>}>
        Requested by {q.requested_by_name} on {fmtDate(q.created_at, true)}
      </PageHeader>
      <StaleNotice searchParams={searchParams} what="request" href={`/workforce/requests/${id}`} />
      <Flash searchParams={searchParams.then((sp) => (sp.error?.startsWith("STALE") ? {} : sp))} />
      <div className="grid g-main">
        <div className="stack">
          <Card title="Request">
            <dl className="kv"><dt>Need</dt><dd>{q.reason}</dd><dt>Owner team</dt><dd>{q.owner_team}</dd><dt>Approver</dt><dd>Operations manager (supervisor)</dd>
              {q.staff_name && <><dt>Person</dt><dd>{q.staff_name}</dd></>}
              <dt>Window</dt><dd>{q.window_start ? `${fmtDate(q.window_start)} – ${fmtDate(q.window_end)}` : "Not set"}</dd></dl>
          </Card>
          <Card title="History" sub="Every change with actor, role and reason — append-only">
            <ol className="timeline">{transitions.map((t: any) => (
              <li key={t.version}><b>v{t.version}</b> <Badge tone={TONE[t.to_status]}>{t.to_status}</Badge>
                <div className="small muted">{t.actor} ({t.actor_role.replace(/_/g, " ")}) · {fmtDate(t.at, true)}</div><div className="small">“{t.reason}”</div></li>
            ))}</ol>
          </Card>
        </div>
        <Card title="Action">
          {terminal ? <p className="small muted" style={{ margin: 0 }}>This request is {q.status}; it can no longer change.</p> : allowed.length === 0 ? <p className="small muted" style={{ margin: 0 }}>Waiting for a supervisor. You can view but not act on this request.</p> : (
            <form action={move} className="form">
              <input type="hidden" name="id" value={q.id} /><input type="hidden" name="v" value={q.version} />
              <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Next status</legend>
                {allowed.map((s: string, i: number) => <label key={s} className="choice"><input type="radio" name="to" value={s} defaultChecked={i === 0} required /> {ACTION[s]}</label>)}</fieldset>
              <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} /></label>
              <button className="btn btn-primary" type="submit">Record</button>
            </form>
          )}
        </Card>
      </div>
    </>
  );
}
