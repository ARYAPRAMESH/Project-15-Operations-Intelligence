import { load } from "../../_lib/api";
import { Badge, Card, Icon, Kpi, PageHeader, Unavailable, fmtDate, fmtNum } from "../../_components/ui";

export const metadata = { title: "AI provider status" };
const HEALTH: Record<string, string> = { healthy: "ok", degraded: "warn", misconfigured: "bad", disabled: "neutral" };

export default async function AiStatus() {
  const res = await load("/api/v1/ai/provider-status");
  if (!res.ok) return <><PageHeader eyebrow="Agentic investigation" title="AI provider status" /><Unavailable error={res.error} /></>;
  const d = res.data;
  const runs = d.profiles.reduce((a: number, p: any) => a + p.runs_30d, 0), ok = d.profiles.reduce((a: number, p: any) => a + p.succeeded_30d, 0);
  return (
    <>
      <PageHeader eyebrow="Agentic investigation" title="AI provider status">
        Health of the configured agent profiles. {d.configuration}
      </PageHeader>
      <div className="grid g4 section">
        <Kpi label="Profiles" value={d.profiles.length} icon="cpu" foot={`${d.profiles.filter((p: any) => p.enabled).length} enabled`} />
        <Kpi label="Runs (30 days)" value={fmtNum(runs)} icon="activity" tone="violet" foot={`${ok} produced a draft`} />
        <Kpi label="Failed safely" value={fmtNum(d.profiles.reduce((a: number, p: any) => a + p.failed_30d + p.blocked_30d, 0))} icon="shield" tone="amber" foot="No output published" />
        <Kpi label="Deterministic fallback" value="Available" icon="check" tone="teal" foot="Baseline review never depends on a model" />
      </div>
      <div className="grid g2">{d.profiles.map((p: any) => (
        <Card key={p.key} title={p.key} sub={`${p.provider} · ${p.model} · ${p.environment} · v${p.version}`} action={<Badge tone={HEALTH[p.health]}>{p.health}</Badge>}>
          <dl className="kv">
            <dt>Default</dt><dd>{p.default ? "Yes" : "No"}</dd>
            <dt>Endpoint</dt><dd>{p.endpoint ? <><span className="mono">{p.endpoint.ref}</span> {p.endpoint.allowlisted ? <Badge tone="ok">allowlisted</Badge> : <Badge tone="bad">not allowlisted</Badge>}</> : "Offline (no network)"}</dd>
            <dt>Credential</dt><dd>{p.secret ? (p.secret.configured ? <Badge tone="ok">reference resolves</Badge> : <Badge tone="neutral">not configured</Badge>) : "None required"} <span className="small muted">value never shown</span></dd>
            <dt>Limits</dt><dd className="small">{p.limits.max_tool_calls} tool calls · {fmtNum(p.limits.max_total_tokens)} tokens · {p.limits.timeout_seconds}s timeout</dd>
            <dt>Last 30 days</dt><dd>{p.runs_30d} runs · {p.succeeded_30d} drafts · {p.failed_30d} failed · {p.blocked_30d} blocked</dd>
            <dt>Last failure</dt><dd className="mono small">{p.last_failure ?? "—"}</dd>
            <dt>Last run</dt><dd>{fmtDate(p.last_run, true)}</dd>
            <dt>Average tokens</dt><dd>{fmtNum(p.avg_tokens)}</dd>
          </dl>
          {p.note && <p className="small muted" style={{ marginBottom: 0 }}><Icon name="info" size={14} /> {p.note}</p>}
        </Card>
      ))}</div>
    </>
  );
}
