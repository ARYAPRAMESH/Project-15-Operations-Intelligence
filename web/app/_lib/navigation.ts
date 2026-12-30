import type { NavItem } from "../_components/nav";
import type { Session } from "./api";

/* Navigation shows implemented, authorized capabilities only (Set 02 · 13).
   Each entry names the phase that delivered it and the capability that unlocks it. */
type Entry = NavItem & { phase: string; anyOf: string[]; org?: boolean };  // org: needs an organization-level grant

const ENTRIES: Entry[] = [
  { phase: "P01", href: "/", label: "Home", icon: "home", group: "Workspace", anyOf: [] },
  { phase: "P03", href: "/portfolio", label: "Executive dashboard", icon: "chart", group: "Portfolio intelligence", anyOf: ["portfolio.read"] },
  { phase: "P03", href: "/portfolio/signals", label: "Signals", icon: "flag", group: "Portfolio intelligence", anyOf: ["portfolio.read"] },
  { phase: "P03", href: "/briefs", label: "Review briefs", icon: "file", group: "Portfolio intelligence", anyOf: ["portfolio.read"] },
  { phase: "P03", href: "/portfolio/policy", label: "Measurement policy", icon: "target", group: "Portfolio intelligence", anyOf: ["portfolio.read"] },
  { phase: "P04", href: "/investigations", label: "Investigations", icon: "search", group: "Investigation", anyOf: ["investigations.run", "findings.read"] },
  { phase: "P04", href: "/findings", label: "Findings", icon: "bulb", group: "Investigation", anyOf: ["investigations.run", "findings.read"] },
  { phase: "P04", href: "/ai-status", label: "AI provider status", icon: "cpu", group: "Investigation", anyOf: ["ai.status"], org: true },
  { phase: "P05", href: "/decisions", label: "Decision inbox", icon: "gavel", group: "Decisions and actions", anyOf: ["decisions.make"] },
  { phase: "P05", href: "/interventions", label: "Interventions", icon: "target", group: "Decisions and actions", anyOf: ["interventions.read", "interventions.manage"] },
  { phase: "P06", href: "/improvement", label: "Recurring issues", icon: "refresh", group: "Continuous improvement", anyOf: ["improvement.read"] },
  { phase: "P06", href: "/improvements", label: "Improvement register", icon: "trend", group: "Continuous improvement", anyOf: ["improvement.read"] },
  { phase: "P07", href: "/workforce", label: "Coverage", icon: "calendar", group: "Workforce", anyOf: ["workforce.read", "workforce.aggregate"] },
  { phase: "P07", href: "/workforce/skills", label: "Skills and dependencies", icon: "workforce", group: "Workforce", anyOf: ["workforce.read", "workforce.aggregate"] },
  { phase: "P07", href: "/workforce/workload", label: "Team workload", icon: "activity", group: "Workforce", anyOf: ["workforce.read", "workforce.aggregate"] },
  { phase: "P07", href: "/workforce/requests", label: "Support requests", icon: "users", group: "Workforce", anyOf: ["workforce.request"] },
  { phase: "P08", href: "/leadership", label: "Leadership centre", icon: "chart", group: "Leadership and planning", anyOf: ["reviews.read", "reviews.manage", "scenarios.read", "scenarios.manage"] },
  { phase: "P08", href: "/leadership/reviews", label: "Operating reviews", icon: "file", group: "Leadership and planning", anyOf: ["reviews.read", "reviews.manage"] },
  { phase: "P08", href: "/leadership/scenarios", label: "Staffing scenarios", icon: "layers", group: "Leadership and planning", anyOf: ["scenarios.read", "scenarios.manage"], org: true },
  { phase: "P01", href: "/services", label: "Service portfolio", icon: "layers", group: "Service management", anyOf: ["registry.read"] },
  { phase: "P02", href: "/incidents", label: "Incidents", icon: "alert", group: "Operational data", anyOf: ["records.read"] },
  { phase: "P02", href: "/cases", label: "Cases", icon: "ticket", group: "Operational data", anyOf: ["records.read"] },
  { phase: "P02", href: "/intake", label: "Data intake", icon: "upload", group: "Operational data", anyOf: ["intake.manage"], org: true },
  { phase: "P09", href: "/integrations", label: "Integration centre", icon: "plug", group: "Operational data", anyOf: ["integrations.read", "integrations.manage"], org: true },
  { phase: "P10", href: "/publications", label: "Governed publications", icon: "shield", group: "Operational data", anyOf: ["publication.read"], org: true },
  { phase: "P02", href: "/quality", label: "Data quality", icon: "target", group: "Operational data", anyOf: ["quality.read"] },
  { phase: "P01", href: "/admin", label: "Administration", icon: "users", group: "Governance", anyOf: ["admin.manage"], org: true },
  { phase: "P01", href: "/audit", label: "Audit trail", icon: "shield", group: "Governance", anyOf: ["audit.read"] },
  { phase: "P00", href: "/system", label: "System status", icon: "server", group: "Governance", anyOf: ["system.read", "admin.manage"] },
];

export function navFor(s: Session): NavItem[] {
  return ENTRIES.filter((e) => e.anyOf.length === 0 || e.anyOf.some((c) => (e.org ? s.org_capabilities ?? [] : s.capabilities).includes(c)))
    .map(({ href, label, icon, group }) => ({ href, label, icon, group }));
}
