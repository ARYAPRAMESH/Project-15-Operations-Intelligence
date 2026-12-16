import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { IV_LABEL, IV_TONE, OUTCOME_STATE, RESULT_LABEL, RESULT_TONE } from "../../_components/labels";
import { Badge, Card, Empty, Flash, Kpi, PageHeader, Unavailable, fmtDate } from "../../_components/ui";

export const metadata = { title: "Improvement register" };

async function create(formData: FormData) {
  "use server";
  const change = formData.get("change_at");
  const r = await api<any>("/api/v1/improvements", { json: { intervention_id: formData.get("intervention_id"), metric: formData.get("metric"),
    title: formData.get("title") || undefined, hypothesis: formData.get("hypothesis") || undefined, change_at: change ? `${change}T00:00:00Z` : undefined } });
  if (r.ok) redirect(`/improvements/${r.data.id}?ok=${encodeURIComponent("Improvement created; its baseline plan is frozen.")}`);
  redirect(flash("/improvements", r, ""));
}

export default async function Register({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const res = await load("/api/v1/improvements");
  if (!res.ok) return <><PageHeader eyebrow="Continuous improvement" title="Improvement register" /><Unavailable error={res.error} /></>;
  const { items, candidates, metrics, can_manage } = res.data;
  const n = (f: (i: any) => boolean) => items.filter(f).length;
  return (
    <>
      <PageHeader eyebrow="Continuous improvement" title="Improvement register">
        Each improvement links an intervention to a frozen before/after measurement plan. Getting the work done and measuring its effect are tracked separately.
      </PageHeader>
      <Flash searchParams={searchParams} />
      <div className="grid g4 section">
        <Kpi label="Improvements" value={items.length} icon="target" foot="Tracked interventions" />
        <Kpi label="Work completed" value={n((i) => i.intervention_status === "completed")} icon="check" tone="teal" foot="Execution status" />
        <Kpi label="Effect published" value={n((i) => i.outcome_state === "approved")} icon="chart" tone="violet" foot={`${n((i) => i.outcome_result === "improved" && i.outcome_state === "approved")} improved`} />
        <Kpi label="Awaiting measurement" value={n((i) => !i.outcome_result)} icon="clock" tone="amber" foot="No outcome recorded" />
      </div>
      <div className="grid g-main">
        <Card flush title="Register">
          {items.length === 0 ? <Empty title="No improvements yet" icon="target" /> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Improvement</th><th>Offering</th><th>Work</th><th>Measured effect</th><th>Follow-up ends</th></tr></thead>
              <tbody>{items.map((i: any) => (
                <tr key={i.id}><th scope="row"><Link href={`/improvements/${i.id}`}>{i.title}</Link><span className="cell-sub">{metrics[i.metric]} · policy v{i.policy_version}{i.recurrence_label ? ` · ${i.recurrence_label}` : ""}</span></th>
                  <td>{i.offering}</td><td><Badge tone={IV_TONE[i.intervention_status]}>{IV_LABEL[i.intervention_status]}</Badge></td>
                  <td>{i.outcome_result ? <><Badge tone={RESULT_TONE[i.outcome_result]}>{RESULT_LABEL[i.outcome_result]}</Badge><span className="cell-sub">{OUTCOME_STATE[i.outcome_state]}</span></> : <span className="muted small">Not measured yet</span>}</td>
                  <td className="small nowrap">{fmtDate(i.after_end)}</td></tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        {can_manage && (
          <Card title="Track an intervention" sub="The comparison criteria are frozen from the current measurement policy">
            {candidates.length === 0 ? <Empty title="Every intervention is already tracked" icon="check" /> : (
              <form action={create} className="form">
                <label className="field">Intervention<select name="intervention_id" required>{candidates.map((c: any) => <option key={c.id} value={c.id}>{c.title} · {c.offering} ({IV_LABEL[c.status]})</option>)}</select></label>
                <label className="field">Measure<select name="metric">{Object.entries(metrics).map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}</select></label>
                <label className="field">Title <span className="hint">Optional</span><input name="title" maxLength={160} /></label>
                <label className="field">Expected effect <span className="hint">Optional</span><textarea name="hypothesis" rows={2} maxLength={600} /></label>
                <label className="field">Change took effect <span className="hint">Defaults to approval date</span><input type="date" name="change_at" /></label>
                <button className="btn btn-primary" type="submit">Create and freeze plan</button>
              </form>
            )}
          </Card>
        )}
      </div>
    </>
  );
}
