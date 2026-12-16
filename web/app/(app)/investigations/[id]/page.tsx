import Link from "next/link";
import { load } from "../../../_lib/api";
import { BarChart } from "../../../_components/charts";
import { AutoRefresh } from "../../../_components/refresh";
import { Badge, Card, Empty, Flash, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtNum, fmtPct } from "../../../_components/ui";
import { RUN_LABEL as STATE_LABEL, RUN_TONE as STATE_TONE } from "../../../_components/labels";

export const metadata = { title: "Investigation" };

const FAILURE: Record<string, string> = {
  PROFILE_DISABLED: "The agent profile is disabled in this environment.", PROFILE_INVALID: "The agent profile names an unknown provider.",
  ENDPOINT_NOT_ALLOWED: "The profile's endpoint is not in the deployment allowlist.", SECRET_UNAVAILABLE: "The profile's credential reference does not resolve.",
  PROVIDER_TIMEOUT: "The model provider did not respond in time.", BUDGET_EXHAUSTED: "The run hit its tool-call or token budget.",
  VALIDATION_FAILED: "The draft did not match the required structure.", NO_GROUNDED_HYPOTHESIS: "No hypothesis cited evidence the run retrieved.",
  AUTHORIZATION_REVOKED: "The requester's authority was revoked before publication.", PROVIDER_UNREACHABLE: "The provider endpoint could not be reached.",
};

export default async function Run({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> }) {
  const { id } = await params;
  const [res, ev] = await Promise.all([load(`/api/v1/investigations/${id}`), load(`/api/v1/investigations/${id}/evidence`)]);
  if (!res.ok) return <><PageHeader eyebrow="Agentic investigation" title="Investigation" /><Unavailable error={res.error} /></>;
  const { run: r, finding, tool_outcomes: to } = res.data;
  const b = r.baseline;
  const pending = r.state === "queued" || r.state === "running";
  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb"><Link href="/investigations">Investigations</Link> / {r.offering}</nav>
      <PageHeader eyebrow={`Investigation · ${r.offering}`} title={r.question}
        actions={<Badge tone={STATE_TONE[r.state]}>{STATE_LABEL[r.state]}</Badge>}>
        Requested by {r.requested_by_name} · {fmtDate(r.created_at, true)} · cut-off {fmtDate(r.cutoff, true)} · policy v{r.policy_version} · profile <span className="mono">{r.profile_key}</span> ({r.provider}, {r.model})
      </PageHeader>
      <Flash searchParams={searchParams} />
      <AutoRefresh active={pending} />
      {finding && <div className="alert alert-ok section"><Icon name="check" /><div><b>Draft finding ready for human review.</b> <Link href={`/findings/${finding.id}`}>Open “{finding.title}”</Link> — status {finding.status.replace("_", " ")}, revision {finding.current_revision}.</div></div>}
      {(r.state === "failed" || r.state === "blocked") && <div className="alert alert-warn section"><Icon name="alert" /><div><b>{r.state === "blocked" ? "Blocked" : "Failed safely"} · <span className="mono">{r.failure_code}</span></b> — {FAILURE[r.failure_code] ?? r.failure_detail}
        {" "}Nothing was published. The deterministic review below remains available.</div></div>}
      <div className="grid g4 section">
        <Kpi label="Tool calls" value={fmtNum(r.usage?.tool_calls ?? 0)} icon="cpu" foot={`${to.ok ?? 0} ok · ${to.denied ?? 0} denied · ${to.invalid ?? 0} invalid`} />
        <Kpi label="Evidence read" value={ev.ok ? ev.data.items.length : "—"} icon="file" tone="teal" foot="Records the agent retrieved" />
        <Kpi label="Tokens" value={fmtNum((r.usage?.input_tokens ?? 0) + (r.usage?.output_tokens ?? 0))} icon="activity" tone="violet" foot={`${r.usage?.provider_turns ?? 0} provider turns`} />
        <Kpi label="Rejected claims" value={r.diagnostics?.rejected_hypotheses?.length ?? 0} icon="shield" tone="amber" foot={r.diagnostics?.ignored_fields ? `Ignored fields: ${r.diagnostics.ignored_fields.join(", ")}` : "Ungrounded hypotheses dropped"} />
      </div>
      {b && (
        <div className="grid g2 section">
          <Card title="Deterministic baseline" sub="Computed without AI from the pinned snapshot — always available">
            <BarChart label="Breach rate: reassigned versus not reassigned" height={170} format={(v) => `${Math.round(v * 100)}%`}
              data={[{ label: `Reassigned · ${b.reassigned.measured}`, value: b.reassigned.breach_rate, color: "#e11d48" }, { label: `Not reassigned · ${b.not_reassigned.measured}`, value: b.not_reassigned.breach_rate, color: "#0f9d8a" }]} />
            <p className="small muted">SLA breach rate among closed items measured in the {b.window_days}-day window. Compliance overall {fmtPct(b.sla_compliance.value)}; reassignment rate {fmtPct(b.reassignment_rate.value)}.</p>
          </Card>
          <Card title="Related pattern · resolver handoffs" sub={`${b.pattern.reassigned_items} of ${b.pattern.closed_items} closed items reassigned`}>
            {b.pattern.pairs.length === 0 ? <Empty title="No handoffs in the window" /> : (
              <ul className="list">{b.pattern.pairs.map((p: any) => (
                <li key={`${p.from}-${p.to}`} style={{ display: "grid", gridTemplateColumns: "1fr 120px 2.5rem", gap: ".6rem", alignItems: "center" }}>
                  <span><b>{p.from}</b> → <b>{p.to}</b></span>
                  <div className="progress"><span style={{ width: `${(100 * p.count) / b.pattern.pairs[0].count}%`, background: "#7c3aed" }} /></div>
                  <span className="right">{p.count}</span></li>
              ))}</ul>
            )}
          </Card>
        </div>
      )}
      {ev.ok && (
        <div className="grid g-main section">
          <Card flush title="Evidence explorer" sub="Exactly the records this run read, at the version it read">
            {ev.data.items.length === 0 ? <Empty title="No records retrieved" /> : (
              <div className="table-wrap"><table className="data">
                <thead><tr><th>Record</th><th>Priority</th><th>Status</th><th>Selected by</th><th>Version read</th></tr></thead>
                <tbody>{ev.data.items.map((e: any) => (
                  <tr key={e.record_id}><th scope="row"><Link className="mono" href={`/work-items/${e.record_id}`}>{e.source_id}</Link><span className="cell-sub">{e.record_type}</span></th>
                    <td>{e.priority ?? "—"}</td><td>{e.status.replace(/_/g, " ")}</td><td className="mono small">{e.selected_by}</td>
                    <td className="small nowrap">{fmtDate(e.provider_version, true)}{e.newer_version_available && <span className="cell-sub"><Badge tone="warn">newer version exists</Badge></span>}</td></tr>
                ))}</tbody>
              </table></div>
            )}
          </Card>
          <Card title="Tool audit" sub="Every call the agent attempted, validated server-side">
            <ol className="timeline">{ev.data.tool_calls.map((t: any, i: number) => (
              <li key={i} className={t.outcome === "ok" ? "" : "future"}>
                <b className="mono">{t.tool}</b> <Badge tone={t.outcome === "ok" ? "ok" : t.outcome === "denied" ? "bad" : "warn"}>{t.outcome}</Badge>
                <div className="small muted">step {t.step} · args {t.args_digest}{t.result_count !== null ? ` · ${t.result_count} results` : ""}</div>
                {t.detail && <div className="small">{t.detail}</div>}
              </li>
            ))}</ol>
            {r.diagnostics?.rejected_hypotheses?.length > 0 && <>
              <div className="divider" /><b className="small">Rejected by validation</b>
              <ul className="list">{r.diagnostics.rejected_hypotheses.map((h: any, i: number) => <li key={i}><span className="small">{h.statement}<span className="cell-sub">{h.reason.replace(/_/g, " ")}</span></span></li>)}</ul></>}
          </Card>
        </div>
      )}
    </>
  );
}
