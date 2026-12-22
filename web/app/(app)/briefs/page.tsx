import Link from "next/link";
import { load } from "../../_lib/api";
import { RatioValue } from "../../_components/measures";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate, fmtNum } from "../../_components/ui";

export const metadata = { title: "Review briefs" };

export default async function Briefs() {
  const res = await load("/api/v1/review-briefs");
  if (!res.ok) return <><PageHeader eyebrow="Portfolio intelligence" title="Review briefs" /><Unavailable error={res.error} /></>;
  return (
    <>
      <PageHeader eyebrow="Portfolio intelligence" title="Review briefs">
        Immutable snapshots of the portfolio for a review meeting. Each brief pins its cut-off, window, policy version and every figure, so it reads the same later even if the policy changes.
      </PageHeader>
      <Card flush title={`${res.data.items.length} ${res.data.items.length === 1 ? "brief" : "briefs"}`} sub={res.data.can_create ? <>Save a new brief from the <Link href="/portfolio">Executive dashboard</Link></> : "Read only"}>
        {res.data.items.length === 0 ? <Empty title="No briefs yet" icon="file">Briefs saved from the dashboard appear here.</Empty> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Brief</th><th>Cut-off</th><th>Scope</th><th>Policy</th><th className="num">Opened</th><th>SLA compliance</th><th className="num">Signals</th></tr></thead>
            <tbody>{res.data.items.map((b: any) => (
              <tr key={b.id}>
                <th scope="row"><Link href={`/briefs/${b.id}`}>{b.title}</Link><span className="cell-sub">{b.created_by ?? "—"} · {fmtDate(b.created_at, true)}</span></th>
                <td className="small nowrap">{fmtDate(b.cutoff, true)}<span className="cell-sub">{b.window_days}-day window</span></td>
                <td><Badge tone="neutral">{b.scope?.scope === "organization" ? "Organization-wide" : `${b.scope?.offering_ids?.length ?? 0} ${(b.scope?.offering_ids?.length ?? 0) === 1 ? "offering" : "offerings"}`}</Badge></td>
                <td><Badge tone="synthetic">v{b.policy_version}</Badge></td>
                <td className="num">{fmtNum(b.totals?.opened)}</td>
                <td><RatioValue ratio={b.totals?.sla_compliance} digits={1} /></td>
                <td className="num">{b.signal_count}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  );
}
