import { IV_COLOR, IV_LABEL } from "./labels";

/** Stacked distribution bar for intervention statuses. */
export function StatusBar({ counts }: { counts: Record<string, number> }) {
  const order = ["planned", "in_progress", "blocked", "escalated", "completed", "cancelled"];
  const total = order.reduce((a, k) => a + (counts[k] ?? 0), 0);
  if (!total) return null;
  return (
    <div>
      <div role="img" aria-label={order.filter((k) => counts[k]).map((k) => `${IV_LABEL[k]} ${counts[k]}`).join(", ")}
        style={{ display: "flex", height: 14, borderRadius: 999, overflow: "hidden", background: "var(--neutral-soft)" }}>
        {order.filter((k) => counts[k]).map((k) => <span key={k} style={{ width: `${(100 * counts[k]) / total}%`, background: IV_COLOR[k] }} />)}
      </div>
      <div className="pill-row" style={{ marginTop: ".6rem" }}>
        {order.filter((k) => counts[k]).map((k) => (
          <span key={k} className="small" style={{ display: "inline-flex", alignItems: "center", gap: ".35rem", marginRight: ".9rem" }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, background: IV_COLOR[k] }} />{IV_LABEL[k]} <b>{counts[k]}</b></span>
        ))}
      </div>
    </div>
  );
}

/** Lifecycle stepper: main path with the current status highlighted; side states shown as a branch. */
export function Lifecycle({ status }: { status: string }) {
  const main = ["planned", "in_progress", "completed"], side = ["blocked", "escalated", "cancelled"];
  const reached = (k: string) => main.indexOf(k) <= Math.max(main.indexOf(status), side.includes(status) ? 1 : -1);
  const dot = (k: string) => {
    const cur = k === status, on = cur || (main.includes(k) && reached(k));
    return (
      <div key={k} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: ".3rem", minWidth: 72 }}>
        <span style={{ width: cur ? 18 : 12, height: cur ? 18 : 12, borderRadius: 999, background: on ? IV_COLOR[k] : "var(--line)",
          boxShadow: cur ? `0 0 0 4px ${IV_COLOR[k]}33` : "none" }} />
        <span className="small" style={{ fontWeight: cur ? 700 : 500, color: on ? "inherit" : "var(--muted)" }}>{IV_LABEL[k]}</span>
      </div>
    );
  };
  return (
    <div aria-label={`Lifecycle: currently ${IV_LABEL[status]}`} role="img" style={{ display: "grid", gap: ".9rem" }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", position: "relative" }}>
        <span style={{ position: "absolute", left: 36, right: 36, top: 8, height: 2, background: "var(--line)" }} />
        {main.map((k) => <div key={k} style={{ position: "relative", background: "var(--card, #fff)" }}>{dot(k)}</div>)}
      </div>
      <div style={{ display: "flex", justifyContent: "space-around", borderTop: "1px dashed var(--line)", paddingTop: ".7rem" }}>{side.map(dot)}</div>
    </div>
  );
}
