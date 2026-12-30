import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { PubBadge } from "../../_components/publication";
import { Card, Empty, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Governed publications" };

async function create(f: FormData) {
  "use server";
  const r = await api<any>("/api/v1/publication/intents", { method: "POST", json: { intervention_id: f.get("intervention_id"), connection_id: f.get("connection_id"),
    target_id: String(f.get("target_id") ?? "").trim(), note: f.get("note") } });
  if (r.ok) redirect(`/publications/${r.data.id}?ok=${encodeURIComponent("Publication requested. A second authorized person must approve the exact content and target.")}`);
  redirect(flash("/publications", r, ""));
}

export default async function Publications({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const r = await load("/api/v1/publication/intents");
  if (!r.ok) return <><PageHeader eyebrow="Integration centre" title="Governed publications" /><Unavailable error={r.error} /></>;
  const d = r.data;
  const items: any[] = d.items;
  const count = (s: string[]) => items.filter((i) => s.includes(i.status)).length;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/integrations">Integration centre</Link> / Governed publications</nav>
      <PageHeader eyebrow="P10 · Governed automation" title="Governed publications">
        One bounded action, <b>add a work note</b> to a source work item, sent only after a second person approves the exact content and target. Adapter: <b>synthetic target</b> only · policy {d.policy_version}
      </PageHeader>
      <Flash searchParams={searchParams} />
      {!d.enabled && <div className="alert alert-warn section" role="status"><Icon name="shield" /><div><b>Publication is disabled in this deployment.</b> Requests, approvals, sending and reconciliation are refused; existing records stay readable and approvals can still be revoked.</div></div>}
      <div className="grid g4 section">
        <Kpi label="Awaiting approval" value={count(["awaiting_approval"])} icon="clock" tone="amber" foot="Need a second authorized person" />
        <Kpi label="Approved, not sent" value={count(["approved", "dispatching"])} icon="check" foot="Approval expires; revalidated at send" />
        <Kpi label="Result unknown" value={count(["unknown"])} icon="alert" tone="rose" foot="Must be reconciled; never resent automatically" />
        <Kpi label="Verified at target" value={count(["succeeded"])} icon="shield" tone="teal" foot={`Machine read-back${count(["attested"]) ? ` · ${count(["attested"])} attested separately` : ""}`} />
      </div>
      <div className="grid g-main section">
        <Card flush title="Publications" sub="Newest first">
          {items.length === 0 ? <Empty title="No publications yet">Nothing has been requested for publication.</Empty> :
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Target</th><th>Intervention</th><th>Status</th><th>Approval expires</th><th>Requested</th></tr></thead>
              <tbody>{items.map((i) => (
                <tr key={i.id}><th scope="row"><Link href={`/publications/${i.id}`}>{i.target_id}</Link><span className="cell-sub">{i.connection_name}</span></th>
                  <td>{i.intervention_title}</td><td><PubBadge state={i.status} /></td>
                  <td>{i.approval_expires_at ? fmtDate(i.approval_expires_at, true) : "—"}</td>
                  <td>{fmtDate(i.created_at, true)}<span className="cell-sub">{i.requested_by_name}</span></td></tr>
              ))}</tbody>
            </table></div>}
        </Card>
        {d.can_request && d.enabled && (
          <Card title="Request a publication" sub="The note is published exactly as written; no AI-generated content is sent">
            <form action={create} className="form">
              <label className="field">Intervention<select name="intervention_id" required>{d.options.interventions.map((o: any) => <option key={o.id} value={o.id}>{o.title} · {o.offering}</option>)}</select></label>
              <label className="field">Connection <span className="hint">Synthetic connections only</span><select name="connection_id" required>{d.options.connections.map((o: any) => <option key={o.id} value={o.id}>{o.name} · {o.table_name}</option>)}</select></label>
              <label className="field">Target work item <span className="hint">An incident or case number already read through this connection</span><input name="target_id" required maxLength={40} /></label>
              <label className="field">Work note<textarea name="note" required minLength={10} maxLength={1000} rows={4} /></label>
              <button className="btn btn-primary" type="submit">Request approval</button>
            </form>
          </Card>
        )}
      </div>
    </>
  );
}
