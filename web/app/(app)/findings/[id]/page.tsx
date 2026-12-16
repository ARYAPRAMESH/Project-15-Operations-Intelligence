import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../../_lib/api";
import { FINDING_TONE } from "../../../_components/labels";
import { Badge, Card, Flash, Icon, PageHeader, Unavailable, fmtDate } from "../../../_components/ui";

export const metadata = { title: "Finding review" };

async function reviewFinding(formData: FormData) {
  "use server";
  const id = String(formData.get("id"));
  const hypothesis_status: Record<string, string> = {};
  for (const [k, v] of formData.entries()) if (k.startsWith("h_") && v) hypothesis_status[k.slice(2)] = String(v);
  const result = await api(`/api/v1/findings/${id}/review`, { json: {
    decision: formData.get("decision"), reason: formData.get("reason"), expected_revision: Number(formData.get("expected_revision")),
    corrections: { recommendation: formData.get("recommendation") || undefined, hypothesis_status },
  } });
  redirect(flash(`/findings/${id}`, result, "Review recorded as a new revision."));
}

const CONF: Record<string, string> = { high: "ok", medium: "info", low: "neutral" };
const HSTATUS: Record<string, string> = { proposed: "info", supported: "ok", not_supported: "neutral" };

export default async function Finding({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const sp = await searchParams;
  const res = await load(`/api/v1/findings/${id}`);
  if (!res.ok) return <><PageHeader eyebrow="Finding" title="Finding" /><Unavailable error={res.error} /></>;
  const { finding: f, revisions, citations, run, can_review } = res.data;
  const cur = revisions[0].content;
  const Cite = ({ rid }: { rid: string }) => { const c = citations[rid]; return c?.restricted ? <Badge tone="neutral">restricted</Badge> :
    <Link href={`/work-items/${rid}`} className="badge b-neutral mono" style={{ textDecoration: "none" }} title={`${c.record_type} · ${c.priority ?? "no priority"} · ${c.status}`}>{c.source_id}</Link>; };
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/findings">Findings</Link> / {f.offering}</nav>
      <PageHeader eyebrow={`Finding · ${f.offering}`} title={cur.title}
        actions={<><Badge tone={FINDING_TONE[f.status]}>{f.status.replace("_", " ")}</Badge> <Badge tone="neutral">Revision {f.current_revision}</Badge></>}>
        From <Link href={`/investigations/${run.id}`}>investigation run</Link> · cut-off {fmtDate(run.cutoff, true)} · policy v{run.policy_version} · {run.provider} ({run.model})
      </PageHeader>
      {f.status === "draft" && <div className="alert alert-info section"><Icon name="info" /><div><b>AI-drafted and not yet reviewed.</b> Hypotheses are proposals grounded in cited records; they are correlations, not conclusions, until a reviewer accepts the finding.</div></div>}
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g-main">
        <div className="stack">
          <Card title="Summary"><p style={{ marginTop: 0 }}>{cur.summary}</p><p className="small muted" style={{ marginBottom: 0 }}><b>Uncertainty:</b> {cur.uncertainty}</p></Card>
          <Card title="Competing hypotheses" sub="Each must cite supporting records the run actually retrieved; opposing evidence is shown alongside">
            <div className="stack">{cur.hypotheses.map((h: any, i: number) => (
              <section key={i} className="card" style={{ boxShadow: "none", margin: 0 }} aria-label={`Hypothesis ${i + 1}`}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: ".6rem" }}><b>H{i + 1}. {h.statement}</b>
                  <span className="nowrap"><Badge tone={CONF[h.confidence]}>{h.confidence} confidence</Badge> <Badge tone={HSTATUS[h.status]}>{h.status.replace("_", " ")}</Badge></span></div>
                <div className="small" style={{ marginTop: ".6rem" }}><span className="delta-good">Supporting ({h.supporting.length})</span> <span className="pill-row" style={{ display: "inline-flex" }}>{h.supporting.map((r: string) => <Cite key={r} rid={r} />)}</span></div>
                <div className="small" style={{ marginTop: ".4rem" }}><span className="delta-bad">Opposing ({h.opposing.length})</span> {h.opposing.length ? <span className="pill-row" style={{ display: "inline-flex" }}>{h.opposing.map((r: string) => <Cite key={r} rid={r} />)}</span> : <span className="muted">none found</span>}</div>
              </section>
            ))}</div>
          </Card>
          <Card title="Data gaps"><ul className="list">{cur.data_gaps.map((g: string, i: number) => <li key={i}><span className="small"><Icon name="alert" size={14} /> {g}</span></li>)}</ul></Card>
          <Card title="Draft recommendation"><p style={{ margin: 0 }}>{cur.recommendation}</p></Card>
        </div>
        <div className="stack">
          {can_review ? (
            <Card title="Review" sub={`You are reviewing revision ${f.current_revision}`}>
              <form action={reviewFinding} className="form">
                <input type="hidden" name="id" value={f.id} /><input type="hidden" name="expected_revision" value={f.current_revision} />
                <fieldset style={{ border: 0, padding: 0, margin: 0 }}><legend className="small muted">Decision</legend>
                  {[["accept", "Accept finding"], ["correct", "Correct and keep in review"], ["request_evidence", "Ask for more evidence"], ["dismiss", "Dismiss"]].map(([v, l], i) =>
                    <label key={v} className="choice"><input type="radio" name="decision" value={v} defaultChecked={i === 1} required /> {l}</label>)}
                </fieldset>
                {cur.hypotheses.map((h: any, i: number) => <label key={i} className="field">H{i + 1} assessment<select name={`h_${i}`} defaultValue=""><option value="">Unchanged ({h.status.replace("_", " ")})</option><option value="supported">Supported</option><option value="not_supported">Not supported</option></select></label>)}
                <label className="field">Corrected recommendation <span className="hint">Optional</span><textarea name="recommendation" rows={3} maxLength={800} defaultValue="" placeholder={cur.recommendation} /></label>
                <label className="field">Reason<textarea name="reason" rows={2} required minLength={5} maxLength={600} placeholder="Why this decision?" /></label>
                <button className="btn btn-primary" type="submit">Record review</button>
              </form>
            </Card>
          ) : <Card title="Review"><p className="small muted" style={{ margin: 0 }}>{f.status === "accepted" || f.status === "dismissed" ? `This finding was ${f.status}; it can no longer be changed.` : "Your role can read but not review findings."}</p></Card>}
          <Card title="Revision history" sub="Append-only">
            <ol className="timeline">{revisions.map((v: any) => (
              <li key={v.revision} className={v.revision === f.current_revision ? "" : "past"}>
                <b>r{v.revision}</b> <Badge tone={v.source === "agent" ? "violet" : "info"}>{v.source === "agent" ? "agent draft" : v.decision.replace("_", " ")}</Badge>
                <div className="small muted">{v.created_by ?? "Investigation agent"} · {fmtDate(v.created_at, true)}</div>
                {v.reason && <div className="small">“{v.reason}”</div>}
              </li>
            ))}</ol>
          </Card>
        </div>
      </div>
    </>
  );
}
