import Link from "next/link";
import { load, qs } from "../../_lib/api";
import { FINDING_TONE } from "../../_components/labels";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Findings" };

export default async function Findings({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const res = await load(`/api/v1/findings${qs({ status: sp.status })}`);
  if (!res.ok) return <><PageHeader eyebrow="Agentic investigation" title="Findings" /><Unavailable error={res.error} /></>;
  const tabs: [string, string][] = [["", "All"], ["draft", "Awaiting review"], ["needs_evidence", "Needs evidence"], ["accepted", "Accepted"], ["dismissed", "Dismissed"]];
  return (
    <>
      <PageHeader eyebrow="Agentic investigation" title="Findings">AI-drafted, human-reviewed findings with every revision kept. Only accepted findings can inform a management decision.</PageHeader>
      <nav className="tabs" aria-label="Finding status">{tabs.map(([k, l]) => <Link key={k} href={`/findings${qs({ status: k })}`} aria-current={(sp.status ?? "") === k ? "page" : undefined}>{l}</Link>)}</nav>
      <Card flush title={`${res.data.items.length} findings`}>
        {res.data.items.length === 0 ? <Empty title="No findings in this view" icon="search" /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Finding</th><th>Offering</th><th>Status</th><th className="num">Revision</th><th>Updated</th></tr></thead>
            <tbody>{res.data.items.map((f: any) => (
              <tr key={f.id}><th scope="row"><Link href={`/findings/${f.id}`}>{f.title}</Link></th><td>{f.offering}</td>
                <td><Badge tone={FINDING_TONE[f.status]}>{f.status.replace("_", " ")}</Badge></td><td className="num">{f.current_revision}</td><td className="small nowrap">{fmtDate(f.updated_at, true)}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  );
}
