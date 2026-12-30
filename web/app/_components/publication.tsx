import { Badge } from "./ui";

/* P10: an unknown result must never look like success (Set 02 · 09). */
const STATUS: Record<string, [string, string]> = {
  awaiting_approval: ["warn", "Awaiting approval"], approved: ["info", "Approved · not sent"], dispatching: ["info", "Sending"],
  unknown: ["bad", "Result unknown · reconcile"], succeeded: ["ok", "Verified at target"], attested: ["violet", "Attested by independent check · not machine-verified"], failed: ["bad", "Failed · not written"], revoked: ["neutral", "Revoked"],
  queued: ["info", "Queued"], sending: ["info", "Sending"], blocked: ["warn", "Blocked · nothing sent"],
};
export function PubBadge({ state }: { state: string }) {
  const [tone, label] = STATUS[state] ?? ["neutral", state];
  return <Badge tone={tone}>{label}</Badge>;
}
export const PUB_HELP: Record<string, string> = {
  PUBLICATION_DISABLED: "Governed publication is disabled in this deployment. Nothing is sent to any source system.",
  APPROVAL_REQUIRED: "A second authorized person must approve the exact content and target first.",
  APPROVAL_REVOKED: "The approval was revoked. Nothing was sent.",
  APPROVAL_EXPIRED: "The approval has expired. Nothing was sent; request a new approval.",
  APPROVAL_STALE: "The publication changed after it was approved.",
  CONTENT_CHANGED: "The content no longer matches the approved payload hash. Dispatch was prevented.",
  TARGET_CHANGED: "The target no longer matches the approved target. Dispatch was prevented.",
  CREDENTIAL_CHANGED: "The connection's credential identity changed after approval. Dispatch was prevented.",
  CONNECTION_CHANGED: "The connection configuration changed after approval. Dispatch was prevented.",
  CONNECTION_DISABLED: "The connection is disabled.",
  LIVE_WRITE_NOT_AUTHORIZED: "Only the synthetic target is enabled. Live source write-back is not authorized.",
  APPROVER_CANNOT_DISPATCH: "The approver cannot also send the publication.",
  APPROVER_NO_LONGER_AUTHORIZED: "The approver no longer holds approval authority.",
  DISPATCHER_NO_LONGER_AUTHORIZED: "The sender no longer holds publication authority.",
  POLICY_CHANGED: "The publication policy changed after approval.",
  RECONCILIATION_REQUIRED: "The previous result is unknown. Reconcile it before any further dispatch.",
  DISPATCH_IN_PROGRESS: "A dispatch is already in progress.",
  ALREADY_PUBLISHED: "This publication is verified at the target and cannot be sent again.",
  ACKNOWLEDGEMENT_LOST: "No acknowledgement came back. The target may or may not hold the note. It is not retried automatically.",
  WORKER_LEASE_LOST: "A worker lost its lease after starting to send. The result is unknown and is not retried automatically.",
  READ_BACK_DIFFERS: "The target acknowledged, but read-back did not match the approved content.",
  TARGET_REJECTED: "The target refused the request and wrote nothing.",
  CONFIRMED_ABSENT: "Read-back confirmed the note is not at the target.",
  ATTESTED_ABSENT: "An independent approver attested that the note is not at the target (read-back was unavailable).",
  ATTESTED_PRESENT: "An independent approver attested that the note is at the target (read-back was unavailable). This is not machine-verified.",
  CONFLICTING_EVIDENCE: "Read-back found different content under this publication's effect key. Resolve at the target; no further dispatch is allowed.",
  READ_BACK_UNAVAILABLE: "The target could not be read back, so the result cannot be confirmed by machine.",
  READ_BACK_AVAILABLE: "The target can be read back, so the result is established by read-back, not by a manual declaration.",
  RECONCILER_NOT_INDEPENDENT: "A manual check must be recorded by an approver who neither requested nor dispatched this publication.",
  MANUAL_EVIDENCE_REQUIRED: "Record the outcome, what was inspected, an explanation, and for a present note its target reference.",
  WORKER_LOST_BEFORE_SEND: "The worker stopped before the send started. Nothing was sent; it can be dispatched again.",
  WORKER_LOST_AFTER_SEND_START: "The worker stopped after the send started. The target may hold the note; it is never resent automatically.",
  SOURCE_STALE: "The connection has not synced recently enough (freshness policy). Sync the connection first.",
  SOURCE_UNHEALTHY: "The connection's last sync did not succeed.",
  SOURCE_CHANGED: "The target work item changed at the source after it was reviewed. Request the publication again.",
  TARGET_NOT_READ_BY_CONNECTION: "This work item has not been read by the selected connection.",
  TARGET_OUTSIDE_INTERVENTION_OFFERING: "The work item belongs to a different service offering than the intervention.",
  INTERVENTION_INELIGIBLE: "The intervention is cancelled; nothing can be published about it.",
  SEND_MAY_BE_IN_PROGRESS: "A worker still holds this dispatch. Try again when it has finished.",
  SELF_APPROVAL: "The person who requested a publication cannot approve it.",
  SELF_RECONCILIATION: "A manual reconciliation must be recorded by an approver other than the requester.",
};
