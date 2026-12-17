import Link from "next/link";
import { redirect } from "next/navigation";
import { api, can, flash, load, qs, session } from "../../../_lib/api";
import { PALETTE } from "../../../_components/charts";
import { Badge, Card, Flash, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Offering" };

async function transfer(formData: FormData) {
  "use server";
  const key = String(formData.get("key"));
  const result = await api(`/api/v1/offerings/${key}/ownership`, { method: "PUT", json: {
    owner_team: formData.get("owner_team"), effective_at: `${formData.get("effective_at")}:00Z`,
    expected_version: Number(formData.get("expected_version")), criticality: formData.get("criticality") || undefined,
  } });
  redirect(flash(`/services/${key}`, result, "Ownership transfer recorded as a new effective-dated version."));
}

async function addResolver(formData: FormData) {
  "use server";
  const key = String(formData.get("key"));
  const from = formData.get("effective_from"), to = formData.get("effective_to");
  const result = await api(`/api/v1/offerings/${key}/resolver-relations`, { json: {
    resolver_team: formData.get("resolver_team"), effective_from: from ? `${from}:00Z` : undefined, effective_to: to ? `${to}:00Z` : undefined,
  } });
  redirect(flash(`/services/${key}`, result, "Resolver relationship added."));
}

async function endResolver(formData: FormData) {
  "use server";
  const key = String(formData.get("key"));
  const result = await api(`/api/v1/offerings/${key}/resolver-relations/${formData.get("id")}`, { method: "PUT", json: {
    expected_version: Number(formData.get("version")) } });
  redirect(flash(`/services/${key}`, result, "Resolver relationship ended now; history is retained."));
}

export default async function Offering({ params, searchParams }: { params: Promise<{ key: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { key } = await params;
  const sp = await searchParams;
  const s = await session();
  const asOf = sp.as_of ? `${sp.as_of}T23:59:59Z` : undefined;
  const [detail, history, teams, audit] = await Promise.all([
    load(`/api/v1/offerings/${key}${qs({ as_of: asOf })}`), load(`/api/v1/offerings/${key}/history${qs({ as_of: asOf })}`),
    load("/api/v1/teams"), Promise.resolve(null),
  ]);
  if (!detail.ok) return <><PageHeader eyebrow="Service portfolio" title="Offering" /><Unavailable error={detail.error} /></>;
  const d = detail.data, h = history.ok ? history.data : { ownership: [], resolver_relations: [] };
  const manage = can(s, "registry.manage");
  const auditRes = can(s, "audit.read") ? await load(`/api/v1/audit/events?target_type=offering&target_id=${d.offering.id}&limit=25`) : null;
  const offeringEvents = auditRes?.ok ? auditRes.data.items : [];
  return (
    <>
      <PageHeader eyebrow="Service portfolio" title={d.offering.name}
        actions={<form className="filters" method="get"><label className="field">As of<input type="date" name="as_of" defaultValue={sp.as_of} /></label><button className="btn" type="submit">Apply</button><Link className="btn btn-ghost" href="/services">All offerings</Link></form>}>
        Effective ownership and resolver relationships as of <b>{fmtDate(d.as_of, true)}</b>. Changes are appended as new versions; earlier periods stay queryable.
      </PageHeader>
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g3">
        <Card title="Effective owner">
          {d.owner ? <dl className="kv"><dt>Team</dt><dd>{d.owner.owner_team_name}</dd><dt>Criticality</dt><dd><Badge>{d.owner.criticality}</Badge></dd>
            <dt>Since</dt><dd>{fmtDate(d.owner.valid_from)}</dd><dt>Until</dt><dd>{d.owner.valid_to ? fmtDate(d.owner.valid_to) : "Open-ended"}</dd>
            <dt>Calendar</dt><dd className="mono">{d.owner.calendar_key}</dd></dl>
            : <p className="muted">No ownership version is effective at this date.</p>}
        </Card>
        <Card title="Resolver teams" sub="Effective at the selected date">
          <ul className="list">{d.resolvers.map((r: any) => <li key={r.id}><span>{r.team_name}</span><span className="small muted">since {fmtDate(r.valid_from)}</span></li>)}
            {d.resolvers.length === 0 && <li className="muted">No resolver relationships at this date.</li>}</ul>
        </Card>
        <Card title="Record"><dl className="kv"><dt>Key</dt><dd className="mono">{d.offering.key}</dd><dt>Ownership version</dt><dd>{d.offering.ownership_version}</dd>
          <dt>Versions</dt><dd>{h.ownership.length}</dd><dt>Resolver periods</dt><dd>{h.resolver_relations.length}</dd></dl></Card>
      </div>

      <Card title="Ownership timeline" sub="Each bar is one effective-dated ownership version" className="section">
        <OwnershipTimeline versions={h.ownership} asOf={d.as_of} />
        <ol className="timeline section">
          {h.ownership.map((v: any) => {
            const future = new Date(v.valid_from) > new Date();
            return <li key={v.id} className={v.effective_at_cutoff ? "" : future ? "future" : "past"}>
              <b>{v.owner_team_name}</b> <Badge>{v.criticality}</Badge> {v.effective_at_cutoff && <Badge tone="ok">Effective at cut-off</Badge>} {future && <Badge tone="warn">Scheduled</Badge>}
              <div className="small muted">{fmtDate(v.valid_from, true)} → {v.valid_to ? fmtDate(v.valid_to, true) : "open-ended"}{v.created_by ? ` · recorded by ${v.created_by}` : " · seeded"}</div>
            </li>;
          })}
        </ol>
      </Card>

      <div className={manage ? "grid g2 section" : "section"}>
        <Card title="Resolver relationship history" flush>
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Resolver team</th><th>From</th><th>To</th><th>Status</th>{manage && <th><span className="sr-only">Action</span></th>}</tr></thead>
            <tbody>{h.resolver_relations.map((r: any) => (
              <tr key={r.id}><th scope="row">{r.team_name}</th><td>{fmtDate(r.valid_from)}</td><td>{r.valid_to ? fmtDate(r.valid_to) : "Open"}</td>
                <td>{r.effective_at_cutoff ? <Badge tone="ok">Effective</Badge> : <Badge tone="neutral">Not effective</Badge>}</td>
                {manage && <td className="right">{!r.valid_to && <form action={endResolver} className="inline"><input type="hidden" name="key" value={key} /><input type="hidden" name="id" value={r.id} /><input type="hidden" name="version" value={r.version} /><button className="btn btn-sm btn-danger" type="submit">End now</button></form>}</td>}
              </tr>))}</tbody>
          </table></div>
        </Card>
        {manage && teams.ok && (
          <div className="stack">
            <Card title="Transfer ownership" sub="Future-dated transfers keep today's owner until the effective time">
              <form action={transfer} className="form">
                <input type="hidden" name="key" value={key} /><input type="hidden" name="expected_version" value={d.offering.ownership_version} />
                <div className="form-row">
                  <label className="field">New owner team<select name="owner_team" required>{teams.data.items.map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
                  <label className="field">Effective at (UTC)<input type="datetime-local" name="effective_at" required /></label>
                </div>
                <label className="field">Criticality<select name="criticality" defaultValue=""><option value="">Keep current</option><option>critical</option><option>high</option><option>medium</option><option>low</option></select></label>
                <button className="btn btn-primary" type="submit">Record transfer</button>
              </form>
            </Card>
            <Card title="Add resolver team">
              <form action={addResolver} className="form">
                <input type="hidden" name="key" value={key} />
                <label className="field">Resolver team<select name="resolver_team" required>{teams.data.items.filter((t: any) => t.kind === "resolver").map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
                <div className="form-row"><label className="field">From<input type="datetime-local" name="effective_from" /></label><label className="field">To (optional)<input type="datetime-local" name="effective_to" /></label></div>
                <button className="btn" type="submit">Add relationship</button>
              </form>
            </Card>
          </div>
        )}
      </div>

      {auditRes && (
        <Card title="Audit for this offering" sub="Most recent first" flush className="section">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Result</th><th>Correlation</th></tr></thead>
            <tbody>{offeringEvents.length === 0 ? <tr><td colSpan={5} className="muted">No recorded changes for this offering yet.</td></tr> :
              offeringEvents.map((e: any) => <tr key={e.id}><td className="nowrap">{fmtDate(e.at, true)}</td><td>{e.actor ?? e.actor_kind}</td><td className="mono">{e.action}</td><td><Badge tone={e.result === "success" ? "ok" : "bad"}>{e.result}</Badge></td><td className="mono small">{e.correlation_id?.slice(0, 8)}</td></tr>)}</tbody>
          </table></div>
        </Card>
      )}
    </>
  );
}

function OwnershipTimeline({ versions, asOf }: { versions: any[]; asOf: string }) {
  if (versions.length === 0) return <p className="muted">No ownership versions.</p>;
  const start = new Date(versions[0].valid_from).getTime();
  const lastStart = new Date(versions[versions.length - 1].valid_from).getTime();
  const end = Math.max(Date.now(), lastStart, new Date(asOf).getTime()) + 60 * 86400000;
  const x = (t: number) => 10 + (980 * (t - start)) / (end - start);
  const cut = x(new Date(asOf).getTime());
  return (
    <svg className="chart" viewBox="0 0 1000 74" role="img" aria-label={`Ownership timeline: ${versions.map((v) => `${v.owner_team_name} from ${v.valid_from}`).join("; ")}`}>
      {versions.map((v, i) => {
        const a = x(new Date(v.valid_from).getTime()), b = x(v.valid_to ? new Date(v.valid_to).getTime() : end);
        return <g key={v.id}><rect x={a} y={14} width={Math.max(2, b - a - 2)} height={26} rx={6} fill={PALETTE[i % PALETTE.length]} opacity={0.85} />
          <text x={a + 8} y={31} fontSize="11" fill="#fff" fontWeight="600">{b - a > 90 ? v.owner_team_name : ""}</text>
          <text x={a} y={56} fontSize="10" fill="#64748b">{new Date(v.valid_from).toISOString().slice(0, 10)}</text></g>;
      })}
      <line x1={cut} x2={cut} y1={6} y2={46} stroke="#0f1c2e" strokeWidth={2} strokeDasharray="3 3" />
      <text x={Math.min(cut + 4, 940)} y={70} fontSize="10" fill="#0f1c2e" fontWeight="700">cut-off</text>
    </svg>
  );
}
