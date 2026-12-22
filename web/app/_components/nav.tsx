"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "./ui";

export type NavItem = { href: string; label: string; icon: string; group: string };

export function NavLinks({ items }: { items: NavItem[] }) {
  const path = usePathname();
  const groups = [...new Set(items.map((i) => i.group))];
  // Longest matching entry wins, so /portfolio/signals highlights "Signals" rather than the dashboard too.
  const best = items.map((i) => i.href).filter((h) => (h === "/" ? path === "/" : path === h || path.startsWith(`${h}/`)))
    .sort((a, b) => b.length - a.length)[0];
  const active = (href: string) => href === best;
  return (
    <nav aria-label="Primary">
      {groups.map((g) => (
        <div key={g}>
          <div className="nav-group">{g}</div>
          <div className="nav">
            {items.filter((i) => i.group === g).map((i) => (
              <Link key={i.href} href={i.href} aria-current={active(i.href) ? "page" : undefined}>
                <Icon name={i.icon} />{i.label}
              </Link>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}
