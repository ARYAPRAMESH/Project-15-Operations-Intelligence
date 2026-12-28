import Link from "next/link";
import { load } from "../../../../_lib/api";
import { StackedBar } from "../../../../_components/charts";
import { ERROR_HELP, StateBadge, segments } from "../../../../_components/integrations";
import { Card, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../../../_components/ui";

export const metadata = { title: "Sync run" };

export default async function SyncJob({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const res = await load(`/api/v1/integrations/sync-jobs/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Sync run" title="Sync run" /><Unavailable error={res.error} /></>;
  const { job: j, pages, discrepancies } = res.data;
  const live = ["queued", "running"].includes(j.state);
  return (
    <>
      {live && <meta httpEquiv="refresh" content="2" />}
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/integrations">Integration centre</Link> / <Link href={`/integrations/${j.connection_id}`}>{j.connection}</Link> / run</nav>
      <PageHeader eyebrow="Sync run" title={`${j.connection} · ${fmtDate(j.created_at, true)}`} actions={<StateBadge state={j.state} />}>
        Requested by {j.requested_by_name ?? "scheduler"} · trigger {j.trigger} · configuration v{j.connection_version} · attempt {j.attempts || "—"}
      </PageHeader>
      <Flash searchParams={searchParams} />
      {live && <div className="alert alert-info section"><Icon name="refresh" /><div>Sync in progress; this page refreshes automatically.</div></div>}
      {j.error_code && <div className="alert alert-bad section"><Icon name="alert" /><div><b>{j.error_code.replace(/_/g, " ")}</b> — {ERROR_HELP[j.error_code] ?? j.error_detail}</div></div>}
      <div className="grid g4 section">
        <Kpi label="Rows read" value={fmtNum(j.counts.seen)} icon="activity" foot={`${j.pages} committed pages of ≤${j.page_size}`} />
        <Kpi label="Accepted" value={fmtNum(j.counts.accepted)} icon="check" tone="teal" foot="New or newer versions" />
        <Kpi label="Replayed" value={fmtNum(j.counts.replayed)} icon="refresh" tone="violet" foot="Already held, same identity" />
        <Kpi label="Retries" value={j.retries} icon="clock" tone={j.retries ? "amber" : "teal"} foot="Back-off on throttling" />
      </div>
      <Card title="Dispositions" sub={j.reconciles ? "Balanced: every row read has exactly one disposition" : "Not balanced"} className="section">
        <StackedBar label="Dispositions" segments={segments(j.counts)} />
      </Card>
      <div className="grid g-main">
        <Card flush title="Checkpointed pages" sub="Each page and its watermark commit in one transaction">
          {pages.length === 0 ? <p className="small muted" style={{ padding: 16, margin: 0 }}>No pages committed.</p> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th className="num">Page</th><th>Cursor to</th><th className="num">Rows</th><th className="num">Accepted</th><th className="num">Replayed</th><th className="num">Attempt</th></tr></thead>
              <tbody>{pages.map((p: any) => (
                <tr key={p.page_no}><td className="num">{p.page_no}</td><td className="small nowrap">{fmtDate(p.to_cursor[0], true)}<span className="cell-sub mono">{p.to_cursor[1].slice(0, 10)}…</span></td>
                  <td className="num">{p.rows}</td><td className="num">{p.counts.accepted}</td><td className="num">{p.counts.replayed}</td><td className="num">{p.attempt}</td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <Card title="Discrepancies" sub={`${discrepancies.length} retained`}>
          {discrepancies.length === 0 ? <p className="small muted" style={{ margin: 0 }}>None.</p> : (
            <ul className="list">{discrepancies.slice(0, 30).map((x: any, i: number) => <li key={i}><span className="small mono">{x.source_id ?? "—"}</span><span className="small">{x.reason.replace(/_/g, " ").toLowerCase()}</span></li>)}</ul>
          )}
        </Card>
      </div>
    </>
  );
}
