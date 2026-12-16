/* Shared status vocabularies for P04+ pages. */
export const RUN_TONE: Record<string, string> = { queued: "info", running: "info", draft_ready: "ok", failed: "bad", blocked: "warn" };
export const RUN_LABEL: Record<string, string> = { queued: "Queued", running: "Running", draft_ready: "Draft ready", failed: "Failed safely", blocked: "Blocked" };
export const FINDING_TONE: Record<string, string> = { draft: "warn", needs_evidence: "warn", accepted: "ok", dismissed: "neutral" };
export const IV_TONE: Record<string, string> = { planned: "info", in_progress: "violet", blocked: "warn", escalated: "bad", completed: "ok", cancelled: "neutral" };
export const IV_LABEL: Record<string, string> = { planned: "Planned", in_progress: "In progress", blocked: "Blocked", escalated: "Escalated", completed: "Completed", cancelled: "Cancelled" };
export const IV_COLOR: Record<string, string> = { planned: "#2563eb", in_progress: "#7c3aed", blocked: "#d97706", escalated: "#e11d48", completed: "#0f9d8a", cancelled: "#94a3b8" };
export const DECISION_LABEL: Record<string, string> = { approve: "Approved", revise: "Sent back for revision", reject: "Rejected", delegate: "Delegated", defer: "Deferred" };
export const DSTATE_LABEL: Record<string, string> = { awaiting: "Awaiting decision", delegated: "Delegated", deferred: "Deferred", approved: "Approved", rejected: "Rejected", revise_requested: "Revision requested" };
export const RESULT_TONE: Record<string, string> = { improved: "ok", no_change: "neutral", worsened: "bad", inconclusive: "warn" };
export const RESULT_LABEL: Record<string, string> = { improved: "Improved", no_change: "No material change", worsened: "Worsened", inconclusive: "Inconclusive" };
export const OUTCOME_STATE: Record<string, string> = { submitted: "Awaiting approval", approved: "Approved and published", superseded: "Superseded" };
