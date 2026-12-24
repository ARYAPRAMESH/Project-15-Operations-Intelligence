import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { Badge, Card, Empty, Flash, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Support requests" };

async function createRequest(formData: FormData) {
  "use server";
  const d = (k: string, end = false) => (formData.get(k) ? `${formData.get(k)}T${end ? "17" : "09"}:00:00Z` : undefined);
  const r = await api<any>("/api/v1/workforce/support-requests", { json: { offering: formData.get("offering"), kind: formData.get("kind"),
    skill: formData.get("skill") || undefined, staff_ref: formData.get("staff_ref") || undefined, reason: formData.get("reason"),
    window_start: d("window_start"), window_end: d("window_end", true) }, headers: { "Idempotency-Key": String(formData.get("key")) } });
  if (r.ok) redirect(`/workforce/requests/${r.data.id}?ok=${encodeURIComponent("Request recorded and sent to a supervisor.")}`);
  redirect(flash("/workforce/requests", r, ""));
}

const TONE: Record<string, string> = { requested: "info", approved: "violet", declined: "neutral", completed: "ok", cancelled: "neutral" };

export default async function Requests({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const [res, offs] = await Promise.all([load("/api/v1/workforce/support-requests"), load("/api/v1/offerings")]);
  if (!res.ok) return <><PageHeader eyebrow="Workforce intelligence" title="Support and training requests" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <PageHeader eyebrow="Workforce intelligence" title="Support and training requests">
        Backup, mentoring, cross-training or temporary pairing. A request records a need; a supervisor approves it. Nothing is assigned automatically.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="grid g-main">
        <Card flush title="Requests">
          {d.items.length === 0 ? <Empty title="No requests yet" icon="users" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Request</th><th>Offering</th><th>Owner team</th><th>Status</th><th>Requested</th></tr></thead>
              <tbody>{d.items.map((q: any) => (
                <tr key={q.id}><th scope="row"><Link href={`/workforce/requests/${q.id}`}>{q.kind_label}{q.skill ? ` · ${q.skill}` : ""}</Link><span className="cell-sub">{q.reason.slice(0, 80)}{q.reason.length > 80 ? "…" : ""}</span></th>
                  <td>{q.offering}</td><td>{q.owner_team}</td><td><Badge tone={TONE[q.status]}>{q.status}</Badge></td><td className="small nowrap">{q.requested_by_name}<span className="cell-sub">{fmtDate(q.created_at, true)}</span></td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <Card title="Record a request" sub="Scoped to offerings you support">
          <form action={createRequest} className="form">
            <input type="hidden" name="key" value={crypto.randomUUID()} />
            <label className="field">Offering<select name="offering" required>{offs.ok && offs.data.items.map((o: any) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>
            <label className="field">Type<select name="kind">{Object.entries(d.kinds).map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}</select></label>
            <label className="field">Skill <span className="hint">Optional</span><select name="skill" defaultValue=""><option value="">—</option>{d.skills.map((s: any) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
            {d.staff.length > 0 && <label className="field">Person <span className="hint">Optional</span><select name="staff_ref" defaultValue=""><option value="">—</option>{d.staff.map((s: any) => <option key={s.ref + s.offering_key} value={s.ref}>{s.display_name}</option>)}</select></label>}
            <div className="grid g2"><label className="field">From<input type="date" name="window_start" /></label><label className="field">To<input type="date" name="window_end" /></label></div>
            <label className="field">Need<textarea name="reason" rows={3} required minLength={10} maxLength={600} placeholder="What support is needed and why?" /></label>
            <button className="btn btn-primary" type="submit">Submit request</button>
          </form>
        </Card>
      </div>
    </>
  );
}
