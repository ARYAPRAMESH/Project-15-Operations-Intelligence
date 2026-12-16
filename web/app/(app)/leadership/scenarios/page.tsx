import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { ScenarioFields, scenarioInputs } from "../../../_components/scenario";
import { Badge, Card, Empty, Flash, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Staffing scenarios" };
async function create(f: FormData) {
  "use server";
  const r = await api<any>("/api/v1/leadership/scenarios", { json: { title: f.get("title"), assumption_source: f.get("assumption_source"), inputs: scenarioInputs(f) } });
  if (r.ok) redirect(`/leadership/scenarios/${r.data.id}?ok=${encodeURIComponent("Scenario calculated. Nothing in staffing or tickets was changed.")}`);
  redirect(flash("/leadership/scenarios", r, ""));
}

export default async function Scenarios({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const res = await load("/api/v1/leadership/scenarios");
  if (!res.ok) return <><PageHeader eyebrow="Leadership and planning" title="Staffing scenarios" /><Unavailable error={res.error} /></>;
  const d = res.data;
  return (
    <>
      <PageHeader eyebrow="Leadership and planning" title="Staffing scenarios">Explore what happens to specialist coverage if people are absent, backup is added or demand changes.</PageHeader>
      <div className="alert alert-info section"><Icon name="info" /><div><b>Hypothetical, not a plan.</b> {d.limitations}</div></div>
      <Flash searchParams={searchParams} />
      <div className="grid g-main">
        <Card flush title="Scenarios">
          {d.items.length === 0 ? <Empty title="No scenarios yet" icon="layers" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Scenario</th><th className="num">Versions</th><th>Baseline gaps</th><th>Scenario gaps</th><th>Author</th></tr></thead>
              <tbody>{d.items.map((s: any) => (
                <tr key={s.id}><th scope="row"><Link href={`/leadership/scenarios/${s.id}`}>{s.title}</Link><span className="cell-sub"><Badge tone="violet">exploration</Badge></span></th>
                  <td className="num">{s.versions}</td><td>{s.baseline?.gap ?? "—"} of {s.baseline?.shifts ?? "—"}</td>
                  <td><Badge tone={s.latest?.gap > s.baseline?.gap ? "bad" : "ok"}>{s.latest?.gap ?? "—"} of {s.latest?.shifts ?? "—"}</Badge></td>
                  <td className="small">{s.created_by}<span className="cell-sub">{fmtDate(s.created_at, true)}</span></td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        {d.can_manage ? (
          <Card title="New scenario" sub={d.roster_window ? `Roster evidence ${fmtDate(d.roster_window.start)} – ${fmtDate(d.roster_window.end)}` : "No roster evidence"}>
            <form action={create} className="form">
              <label className="field">Title<input name="title" required minLength={5} maxLength={160} placeholder="Specialist absence next week" /></label>
              <ScenarioFields d={d} />
              <button className="btn btn-primary" type="submit">Calculate scenario</button>
            </form>
          </Card>
        ) : <Card title="Authoring"><p className="small muted" style={{ margin: 0 }}>Operations managers author scenarios; you can compare them and attach them to reviews.</p></Card>}
      </div>
    </>
  );
}
