import Link from "next/link";
import { load } from "../../../_lib/api";
import { IV_LABEL, IV_TONE } from "../../../_components/labels";
import { Badge, Card, Empty, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Escalations" };

export default async function Escalations() {
  const res = await load("/api/v1/interventions/escalations");
  if (!res.ok) return <><PageHeader eyebrow="Management decisions" title="Escalations and blockers" /><Unavailable error={res.error} /></>;
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/interventions">Interventions</Link> / Escalations</nav>
      <PageHeader eyebrow="Management decisions" title="Escalations and blockers">Interventions that are blocked, escalated or overdue, with the recorded blocker. As of {fmtDate(res.data.as_of, true)}.</PageHeader>
      {res.data.items.length === 0 ? <Card><Empty title="Nothing needs attention" icon="check" /></Card> : (
        <div className="grid g2">{res.data.items.map((i: any) => (
          <Card key={i.id} title={i.title} sub={`${i.offering} · ${i.owner_team}${i.owner_name ? ` · ${i.owner_name}` : ""}`}
            action={<Badge tone={IV_TONE[i.status]}>{IV_LABEL[i.status]}</Badge>}>
            <dl className="kv"><dt>Blocker</dt><dd>{i.blocker ?? "—"}</dd><dt>Due</dt><dd>{fmtDate(i.due_at)} {i.overdue && <Badge tone="bad">overdue</Badge>}</dd>
              <dt>Outcome review</dt><dd>{fmtDate(i.review_at)}</dd></dl>
            <p style={{ marginBottom: 0 }}><Link className="btn btn-sm" href={`/interventions/${i.id}`}>Open and act</Link></p>
          </Card>
        ))}</div>
      )}
    </>
  );
}
