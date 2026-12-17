import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./styles.css";

export const metadata: Metadata = {
  title: { default: "Operations Intelligence", template: "%s · Operations Intelligence" },
  description: "Evidence-backed service operations intelligence (local synthetic environment)",
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
