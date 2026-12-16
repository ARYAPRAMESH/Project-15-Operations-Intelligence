import Link from "next/link";
import { load, qs } from "../_lib/api";
import { StackedBar } from "./charts";
import { Badge, Card, Empty, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "./ui";

type SP = Record<string, string | undefined>;

/** Shared Incident / Case explorer (P02). All filtering and scope enforcement happens in the API. */
export async function Explorer({ kind, sp }: { kind: "incidents" | "cases"; sp: SP }) {
  const filters = { offering: sp.offering, state: sp.state, priority: sp.priority, q: sp.q, cursor: sp.cursor };
  const [list, offerings] = await Promise.all([load(`/api/v1/${kind}${qs({ ...filters, limit: "25" })}`), load("/api/v1/offerings")]);
  const title = kind === "incidents" ? "Incident explorer" : "Case explorer";
  const noun = kind === "incidents" ? "incident" : "case";
  if (!list.ok) return <><PageHeader eyebrow="Operational data" title={title} /><Unavailable error={list.error} /></>;
  const d = list.data;
  const open = d.by_state.open ?? 0, closed = d.by_state.closed ?? 0;
  return (
    <>
      <PageHeader eyebrow="Operational data" title={title}>
        Every synthetic {noun} in your scope as currently accepted from its source. Open one to see its complete observation history,
        held conflicts and lifecycle events.
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label={`Matching ${kind}`} value={fmtNum(d.total)} icon={kind === "incidents" ? "alert" : "ticket"} foot={`As of ${fmtDate(d.as_of, true)}`} />
        <Kpi label="Open" value={fmtNum(open)} icon="clock" tone="amber" foot="Open, in progress or on hold" />
        <Kpi label="Closed" value={fmtNum(closed)} icon="check" tone="teal" foot="Resolved, closed or cancelled" />
        <Kpi label="Open share" value={d.total ? `${Math.round((100 * open) / d.total)}%` : "—"} icon="chart" tone="violet">
          <StackedBar label="Open versus closed" segments={[{ label: "Open", value: open, color: "#d97706" }, { label: "Closed", value: closed, color: "#0f9d8a" }]} />
        </Kpi>
      </div>
      <Card flush title={`${fmtNum(d.total)} ${kind}`} sub="Newest first"
        action={<form className="filters" method="get" aria-label={`Filter ${kind}`}>
          <label className="field">Search<input name="q" defaultValue={sp.q} placeholder="ID or title" /></label>
          <label className="field">Offering<select name="offering" defaultValue={sp.offering ?? ""}><option value="">All in scope</option>
            {offerings.ok && offerings.data.items.map((o: any) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>
          <label className="field">State<select name="state" defaultValue={sp.state ?? ""}><option value="">Any</option><option value="open">Open</option><option value="closed">Closed</option></select></label>
          <label className="field">Priority<select name="priority" defaultValue={sp.priority ?? ""}><option value="">Any</option>{["P1", "P2", "P3", "P4"].map((p) => <option key={p}>{p}</option>)}</select></label>
          <button className="btn" type="submit">Apply</button>
          {(sp.q || sp.offering || sp.state || sp.priority) && <Link className="btn btn-ghost" href={`/${kind}`}>Clear</Link>}
        </form>}>
        {d.items.length === 0 ? <Empty title={`No ${kind} match`} icon="search">Adjust the filters or import data in Data intake.</Empty> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>ID</th><th>Title</th><th>Offering</th><th>Priority</th><th>Status</th><th>Resolver</th><th>Opened</th><th>Closed</th></tr></thead>
            <tbody>{d.items.map((r: any) => (
              <tr key={r.id}>
                <th scope="row"><Link className="mono" href={`/work-items/${r.id}`}>{r.source_id}</Link>{r.has_conflict && <span className="cell-sub"><Badge tone="warn">Held conflict</Badge></span>}</th>
                <td>{r.title ?? <span className="muted">—</span>}<span className="cell-sub">{r.category}</span></td>
                <td>{r.offering}</td>
                <td>{r.priority ? <Badge tone={r.priority === "P1" ? "bad" : r.priority === "P2" ? "warn" : "neutral"}>{r.priority}</Badge> : <Badge tone="neutral">Missing</Badge>}</td>
                <td><Badge tone={r.state_class === "open" ? "info" : "ok"}>{r.status.replace(/_/g, " ")}</Badge></td>
                <td>{r.resolver ?? (r.resolver_raw ? <span title="Not mapped to a registered team">{r.resolver_raw} <Badge tone="warn">unmapped</Badge></span> : <span className="muted">—</span>)}</td>
                <td className="nowrap">{fmtDate(r.opened_at, true)}</td>
                <td className="nowrap">{r.closed_at ? fmtDate(r.closed_at, true) : <span className="muted">—</span>}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
        <div className="actions" style={{ padding: ".75rem 1rem" }}>
          {sp.cursor && <Link className="btn btn-ghost" href={`/${kind}${qs({ ...filters, cursor: undefined })}`}>First page</Link>}
          {d.next_cursor && <Link className="btn" href={`/${kind}${qs({ ...filters, cursor: d.next_cursor })}`}>Next page</Link>}
        </div>
      </Card>
    </>
  );
}
