import { Explorer } from "../../_components/explorer";

export const metadata = { title: "Case explorer" };

export default async function Cases({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  return <Explorer kind="cases" sp={await searchParams} />;
}
