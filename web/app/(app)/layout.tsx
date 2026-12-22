import type { ReactNode } from "react";
import { redirect } from "next/navigation";
import { cookies } from "next/headers";
import { api, session, SESSION_COOKIE } from "../_lib/api";
import { navFor } from "../_lib/navigation";
import { NavLinks } from "../_components/nav";
import { Icon, Logo, initials } from "../_components/ui";

export const dynamic = "force-dynamic";

async function signOut() {
  "use server";
  await api("/api/v1/auth/logout", { method: "POST" });
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/login");
}

export default async function AppLayout({ children }: { children: ReactNode }) {
  const s = await session();
  const roleLabel = s.roles.map((r) => r.label).join(" · ") || "No active role";
  return (
    <div className="shell">
      <a className="skip" href="#main">Skip to content</a>
      <aside className="sidebar">
        <div className="brand"><Logo /><div><b>Operations Intelligence</b><small>Service operations</small></div></div>
        <NavLinks items={navFor(s)} />
        <div className="sidebar-foot">
          <div>{s.organization.name}</div>
          <div>Read-only toward source systems</div>
        </div>
      </aside>
      <div className="main">
        <div className="env-banner">Local synthetic environment · fictional data only · no live source connections</div>
        <header className="topbar">
          <div className="crumbs"><b>{s.organization.name}</b></div>
          <div className="userbox">
            <span className="org-chip">{s.offering_scope === "organization" ? "Organization-wide access" : "Scoped to assigned offerings"}</span>
            <div className="avatar" aria-hidden="true">{initials(s.principal.display_name)}</div>
            <div className="who"><b>{s.principal.display_name}</b><span>{roleLabel}</span></div>
            <form action={signOut}><button className="btn btn-ghost btn-sm" type="submit" title="Sign out"><Icon name="logout" size={16} /><span>Sign out</span></button></form>
          </div>
        </header>
        <main id="main" className="content">{children}</main>
      </div>
    </div>
  );
}
