import Link from "next/link";
import { Icon } from "./ui";

/** Shown after a 409 from optimistic concurrency: the page below has already been re-read. */
export async function StaleNotice({ searchParams, what, href }: { searchParams: Promise<Record<string, string | undefined>>; what: string; href: string }) {
  const sp = await searchParams;
  if (sp.error !== "STALE_VERSION" && sp.error !== "STALE_REVISION") return null;
  return (
    <div className="alert alert-warn section" role="alert"><Icon name="refresh" />
      <div><b>Someone else changed this {what} while you were working.</b> Your change was <b>not</b> applied. The page below now shows the
        current state — compare it, then decide again. <Link href={href}>Reload</Link></div>
    </div>
  );
}
