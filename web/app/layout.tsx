import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./styles.css";

export const metadata: Metadata = { title: "Operations Intelligence", description: "Local synthetic foundation" };

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body><header><strong>Operations Intelligence</strong><span>Local synthetic foundation</span></header>{children}</body></html>;
}
