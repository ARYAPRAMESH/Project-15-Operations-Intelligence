import Link from "next/link";
import { load } from "../../../_lib/api";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate, fmtHours } from "../../../_components/ui";

export const metadata = { title: "Work item history" };

const DISPOSITION: Record<string, [string, string]> = {
  accepted: ["ok", "Accepted"], historical: ["neutral", "Older version · history"], conflict_held: ["warn", "Equal-version conflict · held"],
};

export default async function WorkItem({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const res = await load(`/api/v1/work-items/${id}/history`);
  if (!res.ok) return <><PageHeader eyebrow="Operational data" title="Work item" /><Unavailable error={res.error} /></>;
  const { record: r, observations, events } = res.data;
  const current = res.data.current_visible !== false;
  const kind = r.record_type === "incident" ? "incidents" : "cases";
  const held = observations.filter((o: any) => o.disposition === "conflict_held");
  const ageH = !current ? null : ((r.closed_at ? new Date(r.closed_at) : new Date()).getTime() - new Date(r.opened_at).getTime()) / 36e5;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href={`/${kind}`}>{kind === "incidents" ? "Incidents" : "Cases"}</Link> / <span className="mono">{r.source_id}</span></nav>
      <PageHeader eyebrow={current ? `${r.record_type} · ${r.offering}` : r.record_type} title={current ? `${r.source_id} · ${r.title ?? "Untitled"}` : r.source_id}
        actions={current ? <><Badge tone={r.state_class === "open" ? "info" : "ok"}>{r.status.replace(/_/g, " ")}</Badge> {r.priority && <Badge tone={r.priority === "P1" ? "bad" : "neutral"}>{r.priority}</Badge>}</> : <Badge tone="neutral">historical view</Badge>}>
        Source identity <span className="mono">{r.namespace}/{r.record_type}/{r.source_id}</span>{current && <> · accepted provider version {fmtDate(r.provider_version, true)}</>}
      </PageHeader>
      {!current && <div className="alert section" role="note"><div>
        <b>This record now belongs to an offering outside your scope.</b> You see only the observations and events from the period when an offering in your scope owned it. The current state is not shown.
      </div></div>}
      {held.length > 0 && <div className="alert alert-warn section" role="note"><div>
        <b>{held.length} equal-version conflict{held.length > 1 ? "s" : ""} held for steward review.</b> A later delivery carried the same provider version
        but different content. It is preserved below and does <em>not</em> override the accepted projection; the next newer source version resolves it.
      </div></div>}
      <div className="grid g-main">
        <div className="stack">
          <Card title="Observation history" sub="Append-only facts as delivered by the source, newest provider version first">
            <ol className="timeline">
              {observations.map((o: any) => {
                const [tone, label] = DISPOSITION[o.disposition] ?? ["neutral", o.disposition];
                return <li key={o.id} className={o.is_current ? "" : "past"}>
                  <b>{o.payload.status_raw ?? o.payload.status}</b> <Badge tone={tone}>{label}</Badge> {o.is_current && <Badge tone="ok">Current projection</Badge>}
                  <div className="small muted">Provider version {fmtDate(o.provider_version, true)} · ingested {fmtDate(o.ingested_at, true)} via {o.source_kind ?? "—"} {o.filename && <span className="mono">{o.filename}</span>}</div>
                  <div className="small">Resolver {o.payload.resolver_raw ?? "—"} · priority {o.payload.priority ?? "missing"}{o.payload.closed_at ? ` · closed ${fmtDate(o.payload.closed_at, true)}${o.payload.closed_at_inferred ? " (inferred from update time)" : ""}` : ""}</div>
                </li>;
              })}
            </ol>
          </Card>
          <Card title="Lifecycle events" sub="Assignment and status events from the event feed" flush>
            {events.length === 0 ? <Empty title="No events received" icon="activity">Event coverage may not include this record; metrics treat this as unavailable, not zero.</Empty> : (
              <div className="table-wrap"><table className="data">
                <thead><tr><th>When</th><th>Type</th><th>From</th><th>To</th><th>Event ID</th></tr></thead>
                <tbody>{events.map((e: any) => <tr key={e.event_key}><td className="nowrap">{fmtDate(e.event_at, true)}</td><td><Badge tone={e.event_type === "assignment" ? "info" : "neutral"}>{e.event_type}</Badge></td><td>{e.from_value ?? "—"}</td><td>{e.to_value ?? "—"}</td><td className="mono small">{e.event_key}</td></tr>)}</tbody>
              </table></div>
            )}
          </Card>
        </div>
        {current ? <Card title="Accepted projection">
          <dl className="kv">
            <dt>Offering</dt><dd>{r.offering_key ? <Link href={`/services/${r.offering_key}`}>{r.offering}</Link> : "—"}</dd>
            <dt>Category</dt><dd>{r.category ?? "—"}</dd>
            <dt>Status (source)</dt><dd>{r.status_raw} → <Badge tone={r.state_class === "open" ? "info" : "ok"}>{r.status.replace(/_/g, " ")}</Badge></dd>
            <dt>Resolver</dt><dd>{r.resolver ?? <>{r.resolver_raw ?? "—"} {r.resolver_raw && <Badge tone="warn">unmapped</Badge>}</>}</dd>
            <dt>Opened</dt><dd>{fmtDate(r.opened_at, true)}</dd>
            <dt>Closed</dt><dd>{r.closed_at ? fmtDate(r.closed_at, true) : "—"}</dd>
            <dt>{r.closed_at ? "Elapsed" : "Age"}</dt><dd>{fmtHours(ageH ?? 0)}</dd>
            <dt>Connection</dt><dd>{r.connection_name}</dd>
            <dt>Observations</dt><dd>{observations.length}</dd>
          </dl>
        </Card> : <Card title="Accepted projection"><Empty title="Current state outside your scope" icon="shield">Shown only to viewers with access to the record's current offering.</Empty></Card>}
      </div>
    </>
  );
}
