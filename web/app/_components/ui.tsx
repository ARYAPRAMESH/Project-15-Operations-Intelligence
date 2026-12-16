import type { ReactNode } from "react";

/* ------------------------------------------------------------------ icons */
const PATHS: Record<string, string> = {
  home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  layers: "m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5M3 16l9 5 9-5",
  users: "M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6m13 9v-1a4 4 0 0 0-3-3.9M16 4.1a3 3 0 0 1 0 5.8",
  shield: "M12 3 4 6v6c0 5 3.4 8.3 8 9 4.6-.7 8-4 8-9V6z",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  upload: "M12 16V4m0 0-4 4m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3",
  inbox: "M3 13h5l1.5 3h5L16 13h5M5 5h14l2 8v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6z",
  ticket: "M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4z",
  check: "m5 12 5 5L20 7",
  chart: "M4 20V10m6 10V4m6 16v-7m4 7H2",
  trend: "m3 17 6-6 4 4 8-8M15 7h6v6",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16m10 2-4.35-4.35",
  bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3",
  gavel: "m14 13-7.5 7.5a2.1 2.1 0 0 1-3-3L11 10m5 6 6-6M8 8l6-6m-3 3 8 8",
  refresh: "M20 11A8 8 0 0 0 5.6 6.4L3 9m0-5v5h5m-4 4a8 8 0 0 0 14.4 4.6L21 15m0 5v-5h-5",
  workforce: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8m-8 9v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1",
  calendar: "M7 3v4m10-4v4M3 9h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2",
  plug: "M9 2v6m6-6v6M6 8h12v3a6 6 0 0 1-12 0zm6 9v5",
  cpu: "M9 3v2m6-2v2M9 19v2m6-2v2M3 9h2m-2 6h2m14-6h2m-2 6h2M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2m3 5h4v4h-4z",
  alert: "M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0",
  info: "M12 16v-4m0-4h.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18",
  clock: "M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0",
  logout: "M15 17l5-5-5-5m5 5H9m4 9H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  file: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zm0 0v6h6",
  link: "M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1m2 5a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1",
  activity: "M22 12h-4l-3 9L9 3l-3 9H2",
  target: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18m0-4a5 5 0 1 0 0-10 5 5 0 0 0 0 10m0-4a1 1 0 1 0 0-2 1 1 0 0 0 0 2",
  flag: "M4 21V4m0 0h13l-2 4 2 4H4",
  download: "M12 4v12m0 0-4-4m4 4 4-4M4 20h16",
  server: "M4 4h16v6H4zm0 10h16v6H4zM8 7h.01M8 17h.01",
};

export function Icon({ name, size = 18, label }: { name: string; size?: number; label?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
      strokeLinecap="round" strokeLinejoin="round" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <path d={PATHS[name] ?? PATHS.info} />
    </svg>
  );
}

export function Logo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#60a5fa" /><stop offset="1" stopColor="#7c3aed" /></linearGradient></defs>
      <rect width="40" height="40" rx="10" fill="url(#lg)" />
      <path d="M9 27l7-8 5 5 10-12" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="31" cy="12" r="2.6" fill="#fff" />
    </svg>
  );
}

/* ------------------------------------------------------------------ layout */
export function PageHeader({ eyebrow, title, children, actions }: { eyebrow?: string; title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {children && <p>{children}</p>}
      </div>
      {actions && <div className="actions">{actions}</div>}
    </div>
  );
}

export function Card({ title, sub, action, children, flush, className }: { title?: string; sub?: ReactNode; action?: ReactNode; children: ReactNode; flush?: boolean; className?: string }) {
  return (
    <section className={`card${flush ? " flush" : ""}${className ? ` ${className}` : ""}`} aria-label={title}>
      {(title || action) && (
        <div className="card-head">
          <div>{title && <h2>{title}</h2>}{sub && <p>{sub}</p>}</div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, unit, foot, icon, tone = "blue", children }: { label: string; value: ReactNode; unit?: string; foot?: ReactNode; icon?: string; tone?: string; children?: ReactNode }) {
  return (
    <section className="card kpi" aria-label={label}>
      <div className="label">{label}</div>
      {icon && <div className={`icon-tile tile-${tone}`}><Icon name={icon} size={19} /></div>}
      <div className="value">{value}{unit && <small>{unit}</small>}</div>
      <div className="foot"><span>{foot}</span>{children}</div>
    </section>
  );
}

const TONES: Record<string, string> = {
  ok: "b-ok", success: "b-ok", active: "b-ok", completed: "b-ok", accepted: "b-ok", healthy: "b-ok", approved: "b-ok", closed: "b-neutral", met: "b-ok", improved: "b-ok", covered: "b-ok", done: "b-ok", succeeded: "b-ok", committed: "b-ok", decided: "b-ok", fresh: "b-ok",
  warn: "b-warn", warning: "b-warn", pending: "b-warn", "in review": "b-warn", stale: "b-warn", blocked: "b-warn", held: "b-warn", conflict_held: "b-warn", degraded: "b-warn", needs_evidence: "b-warn", deferred: "b-warn", "awaiting outcome": "b-warn", partial: "b-warn", inconclusive: "b-warn", throttled: "b-warn", high: "b-warn", queued: "b-info", running: "b-info", staged: "b-info", draft: "b-info", proposed: "b-info", "in progress": "b-info", open: "b-info", info: "b-info", medium: "b-info", review: "b-info",
  bad: "b-bad", error: "b-bad", failed: "b-bad", rejected: "b-bad", breached: "b-bad", critical: "b-bad", escalated: "b-bad", cancelled: "b-neutral", dismissed: "b-neutral", deteriorated: "b-bad", gap: "b-bad", uncovered: "b-bad", revoked: "b-neutral", expired: "b-neutral", unknown: "b-neutral", unavailable: "b-neutral", low: "b-neutral", disabled: "b-neutral", merged: "b-violet", synthetic: "b-violet",
};

export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  const key = (tone ?? String(children)).toLowerCase().replace(/_/g, " ");
  const cls = TONES[key] ?? TONES[key.replace(/ /g, "_")] ?? (tone ? `b-${tone}` : "b-neutral");
  return <span className={`badge ${cls}`}>{children}</span>;
}

export function Empty({ title, children, icon = "inbox" }: { title: string; children?: ReactNode; icon?: string }) {
  return <div className="empty"><Icon name={icon} size={34} /><b>{title}</b>{children && <div className="small">{children}</div>}</div>;
}

export function Unavailable({ error }: { error: { code: string; message: string; correlation_id?: string } }) {
  return (
    <div className="alert alert-bad" role="status">
      <Icon name="alert" />
      <div><b>{error.code === "API_UNAVAILABLE" || error.code === "DATABASE_UNAVAILABLE" ? "Service unavailable" : "Unable to load"}</b> — {error.message}
        {error.correlation_id && <div className="small mono">Correlation ID {error.correlation_id}</div>}</div>
    </div>
  );
}

export async function Flash({ searchParams }: { searchParams?: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = (await searchParams) ?? {};
  if (sp.ok) return <div className="alert alert-ok" role="status"><Icon name="check" /><div>{String(sp.ok)}</div></div>;
  if (sp.error) {
    return (
      <div className="alert alert-bad" role="alert"><Icon name="alert" />
        <div><b>{String(sp.error).replace(/_/g, " ")}</b>{sp.msg ? ` — ${sp.msg}` : ""}
          {sp.cid && <div className="small mono">Correlation ID {String(sp.cid)}</div>}</div>
      </div>
    );
  }
  return null;
}

export function SyntheticNotice({ children }: { children: ReactNode }) {
  return <div className="alert alert-info"><Icon name="info" /><div>{children}</div></div>;
}

/* ------------------------------------------------------------------ formatting */
export function fmtDate(value?: string | null, withTime = false): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-GB", withTime
    ? { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC", hour12: false }
    : { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }) + (withTime ? " UTC" : "");
}

export function fmtNum(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("en-GB", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function fmtPct(value: number | null | undefined, digits = 1): string {
  return value === null || value === undefined ? "—" : `${(value * 100).toFixed(digits)}%`;
}

export function fmtHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return "—";
  if (hours < 48) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} d`;
}

export function initials(name: string): string {
  return name.split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
}

export function toLocalInput(value?: string | null): string {
  return value ? value.slice(0, 16) : "";
}
