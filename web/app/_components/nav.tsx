"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "./ui";

export type NavItem = { href: string; label: string; icon: string; group: string };

export function NavLinks({ items }: { items: NavItem[] }) {
  const path = usePathname();
  const groups = [...new Set(items.map((i) => i.group))];
  const active = (href: string) => (href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`));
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
