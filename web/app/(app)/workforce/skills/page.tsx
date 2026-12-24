import { load } from "../../../_lib/api";
import { Badge, Card, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Skills and dependencies" };
const RISK: Record<string, string> = { critical: "bad", elevated: "warn", resilient: "ok", below_min_group: "warn" };
const RISK_TEXT: Record<string, string> = { critical: "Single point of dependency", elevated: "Thin cover", resilient: "Resilient", below_min_group: "Small group: detail withheld" };
const n = (c: any) => (c.suppressed ? <span className="muted small">{c.label}</span> : c.value);

export default async function Skills() {
  const [s, d] = await Promise.all([load("/api/v1/workforce/skills"), load("/api/v1/workforce/dependencies")]);
  if (!s.ok || !d.ok) return <><PageHeader eyebrow="Workforce intelligence" title="Skills and dependencies" /><Unavailable error={(s.ok ? d : s as any).error} /></>;
  const named = s.data.level === "named";
  const people: string[] = named ? Array.from(new Set(s.data.matrix.map((m: any) => m.display_name))) : [];
  return (
    <>
      <PageHeader eyebrow="Workforce intelligence" title="Skills and dependencies">
        Specialist skills valid on {fmtDate(s.data.as_of, true)}. A skill counts only while it is valid; lapsed skills are shown, not counted.
      </PageHeader>
      {!named && <div className="alert alert-info section"><Icon name="shield" /><div>Aggregate view. Groups smaller than {s.data.min_group} are suppressed so that no individual can be inferred.</div></div>}
      <Card title="Specialist dependency" sub="How many people currently hold each offering's specialist skill" className="section">
        <div className="grid g3">{d.data.items.map((i: any) => (
          <div key={i.offering_key} className="card" style={{ boxShadow: "none", margin: 0 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: ".5rem" }}><b>{i.offering}</b><Badge tone={RISK[i.risk]}>{RISK_TEXT[i.risk]}</Badge></div>
            <div className="small muted">{i.skill}</div>
            <div style={{ fontSize: "1.5rem", fontWeight: 700, margin: ".3rem 0" }}>{n(i.valid_specialists)} <span className="small muted" style={{ fontWeight: 500 }}>valid specialists</span></div>
            {i.specialists && <div className="small">{i.specialists.join(", ") || "Nobody"}{i.lapsed.length > 0 && <div className="muted">Lapsed: {i.lapsed.map((l: any) => `${l.name} (${fmtDate(l.valid_to)})`).join(", ")}</div>}</div>}
          </div>
        ))}</div>
      </Card>
      {named ? (
        <Card flush title="Skills matrix" sub="Authorized named view — people by offering skill">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Person</th><th>Team</th>{s.data.by_skill.map((b: any) => <th key={b.skill} className="small">{b.skill}</th>)}</tr></thead>
            <tbody>{people.map((p) => {
              const rows = s.data.matrix.filter((m: any) => m.display_name === p);
              return <tr key={p}><th scope="row">{p}</th><td className="small">{rows[0].team}</td>{s.data.by_skill.map((b: any) => {
                const m = rows.find((r: any) => r.skill === b.skill);
                return <td key={b.skill}>{m ? (m.valid_now ? <Badge tone="ok">valid</Badge> : <Badge tone="warn">lapsed {fmtDate(m.valid_to)}</Badge>) : ""}</td>;
              })}</tr>;
            })}</tbody>
          </table></div>
        </Card>
      ) : (
        <Card flush title="Skills by offering" sub={`Counts below ${s.data.min_group} are suppressed`}>
          <div className="table-wrap"><table className="data"><thead><tr><th>Offering</th><th>Skill</th><th className="num">Valid</th><th className="num">Lapsed</th></tr></thead>
            <tbody>{s.data.by_skill.map((b: any) => <tr key={b.offering + b.skill}><td>{b.offering}</td><td>{b.skill}</td><td className="num">{n(b.valid)}</td><td className="num">{n(b.expired)}</td></tr>)}</tbody></table></div>
        </Card>
      )}
    </>
  );
}
