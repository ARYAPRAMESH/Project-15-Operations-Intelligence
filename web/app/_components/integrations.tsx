import { Badge } from "./ui";

export const HEALTH: Record<string, [string, string]> = {
  healthy: ["ok", "Healthy"], syncing: ["info", "Syncing"], stale: ["warn", "Stale"], blocked: ["bad", "Blocked"],
  failed: ["bad", "Failed"], disabled: ["neutral", "Disabled"], never_synced: ["neutral", "Never synced"],
  succeeded: ["ok", "Succeeded"], queued: ["info", "Queued"], running: ["info", "Running"],
};
export const COUNT_COLORS: Record<string, string> = { accepted: "#0f9d8a", replayed: "#94a3b8", historical: "#7c3aed", conflicting: "#d97706", rejected: "#e11d48" };
export const SCENARIO_LABEL: Record<string, string> = {
  normal: "Normal source", late_data: "Late-arriving updates", throttle: "Throttling (HTTP 429)", expired_auth: "Expired credential", interrupt: "Worker interrupted mid-page",
};
export const ERROR_HELP: Record<string, string> = {
  AUTH_EXPIRED: "The source rejected the credential. Renew the secret behind the credential reference, then sync again. Authentication failures are never retried automatically.",
  RATE_LIMITED: "The source kept throttling after the configured retries with back-off. Try later or reduce the page size.",
  LIVE_NOT_APPROVED: "Live source access needs separate approval. Only the deterministic synthetic adapter runs in this environment.",
  ENDPOINT_NOT_ALLOWED: "The endpoint reference is not in the deployment allowlist.",
  CREDENTIAL_UNAVAILABLE: "The credential reference does not resolve in this environment.",
  CONNECTION_DISABLED: "The connection is disabled; no source call was made.",
  CREDENTIAL_NOT_ALLOWED: "The credential reference is not in the deployment's credential allow-list, so no source call was made. Ask the platform administrator to list it.",
  REDIRECT_REFUSED: "The source answered with a redirect. Redirects are never followed, so the credential is not sent anywhere else. Check the approved endpoint.",
};
/** Schedules are stored configuration; nothing runs them automatically in this environment (P09 limitation). */
export const scheduleText = (s: string) => (s === "manual" ? "manual sync" : `${s} (stored; not run automatically here)`);
export function StateBadge({ state }: { state: string }) {
  const [tone, label] = HEALTH[state] ?? ["neutral", state];
  return <Badge tone={tone}>{label}</Badge>;
}
export function segments(counts: Record<string, number>) {
  return ["accepted", "replayed", "historical", "conflicting", "rejected"].map((k) => ({ label: k, value: counts?.[k] ?? 0, color: COUNT_COLORS[k] }));
}
