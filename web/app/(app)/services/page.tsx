import Link from "next/link";
import { redirect } from "next/navigation";
import { api, canOrg, flash, load, qs, session } from "../../_lib/api";
import { Badge, Card, Empty, Flash, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Service portfolio" };

async function createOffering(formData: FormData) {
  "use server";
  const result = await api("/api/v1/offerings", { json: {
    key: formData.get("key"), name: formData.get("name"), owner_team: formData.get("owner_team"),
    criticality: formData.get("criticality"), effective_at: formData.get("effective_at") ? `${formData.get("effective_at")}:00Z` : undefined,
  } });
  redirect(flash("/services", result, `Offering ${formData.get("name")} created.`));
}

export default async function Services({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const s = await session();
  const sp = await searchParams;
  const asOf = sp.as_of ? `${sp.as_of}T23:59:59Z` : undefined;
  const [offerings, teams] = await Promise.all([load(`/api/v1/offerings${qs({ as_of: asOf })}`), load("/api/v1/teams")]);
  return (
    <>
      <PageHeader eyebrow="Service management" title="Service portfolio"
        actions={<form className="filters" method="get"><label className="field">View as of<input type="date" name="as_of" defaultValue={sp.as_of} /></label><button className="btn" type="submit">Apply</button>{sp.as_of && <Link className="btn btn-ghost" href="/services">Today</Link>}</form>}>
        Every IT service offering with its effective owner, criticality and resolver teams. Choose a date to see ownership as it was — or will be.
      </PageHeader>
      <Flash searchParams={Promise.resolve(sp)} />
      {!offerings.ok ? <Unavailable error={offerings.error} /> : (
        <div className={canOrg(s, "registry.manage") ? "grid g-main" : ""}>
          <Card title={`${offerings.data.items.length} offerings`} sub={`Effective as of ${fmtDate(offerings.data.as_of, true)}`} flush>
            {offerings.data.items.length === 0 ? <Empty title="No offerings in your scope" icon="layers">Ask an administrator for an offering grant.</Empty> : (
              <div className="table-wrap"><table className="data">
                <thead><tr><th>Offering</th><th>Owner team</th><th>Criticality</th><th className="num">Resolvers</th><th>Next change</th></tr></thead>
                <tbody>{offerings.data.items.map((o: any) => (
                  <tr key={o.key}>
                    <th scope="row"><Link href={`/services/${o.key}${qs({ as_of: sp.as_of })}`}>{o.name}</Link><span className="cell-sub mono">{o.key}</span></th>
                    <td>{o.owner_team_name ?? <Badge tone="neutral">No owner at date</Badge>}<span className="cell-sub">since {fmtDate(o.owner_since)}</span></td>
                    <td>{o.criticality ? <Badge>{o.criticality}</Badge> : "—"}</td>
                    <td className="num">{o.resolver_count}</td>
                    <td>{o.next_change_at ? <Badge tone="warn">{fmtDate(o.next_change_at)}</Badge> : <span className="muted">None scheduled</span>}</td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </Card>
          {canOrg(s, "registry.manage") && teams.ok && (
            <Card title="Register an offering" sub="Creates the offering with its first ownership version">
              <form action={createOffering} className="form">
                <label className="field">Name<input name="name" required maxLength={120} placeholder="e.g. Payroll Service" /></label>
                <label className="field">Key<span className="hint">Lowercase letters, digits and dashes</span><input name="key" required pattern="[a-z0-9-]+" maxLength={40} placeholder="payroll" /></label>
                <label className="field">Owner team<select name="owner_team" required>{teams.data.items.map((t: any) => <option key={t.key} value={t.key}>{t.name}</option>)}</select></label>
                <div className="form-row">
                  <label className="field">Criticality<select name="criticality" defaultValue="medium"><option>critical</option><option>high</option><option>medium</option><option>low</option></select></label>
                  <label className="field">Effective from<input type="datetime-local" name="effective_at" /></label>
                </div>
                <button className="btn btn-primary" type="submit">Create offering</button>
              </form>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
