import Link from "next/link";
import type { ReactNode } from "react";
import { Badge, fmtDate, fmtNum, fmtPct } from "./ui";

/* Shared presentation for P03+ measures. A measure that is unavailable is never shown as zero. */

export type Ratio = { value: number | null; numerator: number; denominator: number; status: string; reason?: string };

const REASON: Record<string, string> = {
  insufficient_sample: "Below minimum sample", no_event_coverage: "No event coverage", missing_priority: "Missing priority", no_target: "No target",
};
export const reasonText = (r?: string) => (r ? REASON[r] ?? r.replace(/_/g, " ") : "Unavailable");

export function RatioValue({ ratio, digits = 0 }: { ratio: Ratio | undefined; digits?: number }) {
  if (!ratio || ratio.value === null) return <span title={ratio ? `${ratio.numerator}/${ratio.denominator}` : undefined}><Badge tone="unavailable">{reasonText(ratio?.reason)}</Badge></span>;
  return <>{fmtPct(ratio.value, digits)}</>;
}

export function PriorityMeters({ byPriority }: { byPriority: Record<string, Ratio> }) {
  return (
    <ul className="list">{["P1", "P2", "P3", "P4"].map((p) => { const r = byPriority[p]; return (
      <li key={p} style={{ display: "grid", gridTemplateColumns: "2.2rem 1fr 6.5rem", gap: ".6rem", alignItems: "center" }}>
        <b>{p}</b>
        <div className="progress"><span style={{ width: `${(r.value ?? 0) * 100}%`, background: complianceTone(r.value) }} /></div>
        <span className="small right">{r.value === null ? <Badge tone="unavailable">n = {r.denominator}</Badge> : <>{fmtPct(r.value, 0)} <span className="muted">{r.numerator}/{r.denominator}</span></>}</span>
      </li>); })}
    </ul>
  );
}

export function complianceTone(v: number | null | undefined) {
  if (v === null || v === undefined) return "#94a3b8";
  return v >= 0.85 ? "#0f9d8a" : v >= 0.7 ? "#d97706" : "#e11d48";
}

export function Delta({ cur, base, pct = false, goodWhenUp = true, compact = false }: { cur: number | null | undefined; base: number | null | undefined; pct?: boolean; goodWhenUp?: boolean; compact?: boolean }) {
  if (cur === null || cur === undefined || base === null || base === undefined) return <span className="muted small">{compact ? "—" : "no comparable baseline"}</span>;
  const d = cur - base;
  if (Math.abs(d) < 1e-9) return <span className="muted small">{compact ? "±0" : "no change vs prior window"}</span>;
  const good = goodWhenUp ? d > 0 : d < 0;
  const text = pct ? `${d > 0 ? "+" : ""}${(d * 100).toFixed(1)} pts` : `${d > 0 ? "+" : ""}${fmtNum(d)}${base ? ` (${d > 0 ? "+" : ""}${Math.round((100 * d) / base)}%)` : ""}`;
  if (compact) return <span className={good ? "delta-good" : "delta-bad"} title="Change vs the prior window">{d > 0 ? "▲" : "▼"} {pct ? text : `${d > 0 ? "+" : ""}${fmtNum(d)}`}</span>;
  return <span className={good ? "delta-good" : "delta-bad"}>{d > 0 ? "▲" : "▼"} {text} <span className="muted">vs prior window</span></span>;
}

export function Freshness({ f }: { f: { status: string; latest_source_update: string | null; age_hours: number | null; threshold_hours: number } }) {
  return <Badge tone={f.status === "fresh" ? "ok" : "warn"}>{f.status === "fresh" ? "Data fresh" : f.status === "stale" ? "Data stale" : "No data"}{f.age_hours !== null ? ` · ${f.age_hours < 48 ? `${f.age_hours.toFixed(1)} h` : `${(f.age_hours / 24).toFixed(1)} d`} old` : ""}</Badge>;
}

export function PolicyChip({ p }: { p: { version: number; provenance: string } }) {
  return <Link href="/portfolio/policy" style={{ textDecoration: "none" }}><Badge tone={p.provenance === "synthetic" ? "synthetic" : "ok"}>{p.provenance === "synthetic" ? "Synthetic" : "Approved"} SLA policy v{p.version}</Badge></Link>;
}

export function CutoffForm({ action, cutoff, window, extra }: { action: string; cutoff?: string; window: number; extra?: ReactNode }) {
  return (
    <form className="filters" method="get" action={action} aria-label="Cut-off and window">
      <label className="field">Cut-off date (UTC)<input type="date" name="date" defaultValue={cutoff?.slice(0, 10)} /></label>
      <label className="field">Window<select name="window" defaultValue={String(window)}>{[7, 14, 28, 56, 91].map((w) => <option key={w} value={w}>{w} days</option>)}</select></label>
      {extra}
      <button className="btn" type="submit">Apply</button>
    </form>
  );
}

/** Turn ?date=YYYY-MM-DD into an end-of-day cut-off (capped by the API at "now"). */
export function cutoffParam(date?: string): string | undefined {
  if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return undefined;
  const end = new Date(`${date}T23:59:59Z`);
  return (end.getTime() > Date.now() ? new Date(Date.now() - 60_000) : end).toISOString().replace(/\.\d{3}Z$/, "Z");
}

export const SIGNAL_ICON: Record<string, string> = { demand_increase: "trend", sla_deterioration: "clock", aged_backlog: "inbox", reassignment_high: "refresh" };
/* Display names for rule kinds; the same wording the API uses for raised signals. */
export const SIGNAL_LABEL: Record<string, string> = { demand_increase: "Demand increase", sla_deterioration: "SLA compliance deterioration", aged_backlog: "Aged backlog", reassignment_high: "High reassignment rate" };

export function signalText(s: { kind: string; detail: any }): string {
  const d = s.detail;
  switch (s.kind) {
    case "demand_increase": return d.ratio ? `${d.current} opened vs ${d.baseline} in the prior window (×${d.ratio}, rule ≥ ×${d.threshold})` : `${d.current} vs ${d.baseline} opened — below the minimum sample of ${d.min_denominator}`;
    case "sla_deterioration": return d.drop !== undefined ? `Compliance ${fmtPct(d.current)} vs ${fmtPct(d.baseline)} (−${(d.drop * 100).toFixed(1)} pts, rule ≥ ${(d.threshold * 100).toFixed(0)} pts)` : "Not evaluated — compliance unavailable in one of the windows";
    case "aged_backlog": return d.share !== undefined ? `${d.aged} of ${d.backlog} open items are older than the aged threshold (${fmtPct(d.share)}, rule ≥ ${fmtPct(d.threshold, 0)})` : `Backlog of ${d.backlog} is below the minimum sample of ${d.min_denominator}`;
    case "reassignment_high": return d.rate !== undefined ? `${d.numerator} of ${d.denominator} closed items were reassigned (${fmtPct(d.rate)}, rule ≥ ${fmtPct(d.threshold, 0)})` : "Not evaluated — event coverage or sample insufficient";
    default: return "";
  }
}

export function asOfLine(cutoff: string, window: number) {
  return `${window}-day window ending ${fmtDate(cutoff, true)}`;
}
