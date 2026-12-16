/* Shared status vocabularies for P04+ pages. */
export const RUN_TONE: Record<string, string> = { queued: "info", running: "info", draft_ready: "ok", failed: "bad", blocked: "warn" };
export const RUN_LABEL: Record<string, string> = { queued: "Queued", running: "Running", draft_ready: "Draft ready", failed: "Failed safely", blocked: "Blocked" };
export const FINDING_TONE: Record<string, string> = { draft: "warn", needs_evidence: "warn", accepted: "ok", dismissed: "neutral" };
