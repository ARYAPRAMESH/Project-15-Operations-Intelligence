import { Explorer } from "../../_components/explorer";

export const metadata = { title: "Incident explorer" };

export default async function Incidents({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  return <Explorer kind="incidents" sp={await searchParams} />;
}
