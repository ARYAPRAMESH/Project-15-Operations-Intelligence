export const dynamic = "force-dynamic";

type Summary = {
  offerings: { name: string; total: number; open: number }[];
  worker: { state: "waiting" | "active" | "stale"; last_seen: string | null };
  jobs: Record<string, number>;
};

async function loadSummary(): Promise<Summary | null> {
  try {
    const origin = process.env.OPS_API_ORIGIN ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/api/v1/foundation/summary", origin), {
      cache: "no-store", signal: AbortSignal.timeout(3500)
    });
    return response.ok ? await response.json() as Summary : null;
  } catch {
    return null;
  }
}

export default async function Page() {
  const summary = await loadSummary();
  return <div className="foundation">
  <header><strong>Operations Intelligence</strong><span>Local synthetic foundation</span></header>
  <main>
    <h1>Operations workspace</h1>
    {summary ? <>
      <section aria-labelledby="runtime"><h2 id="runtime">Runtime status</h2>
        <dl><dt>Worker</dt><dd>{summary.worker.state}</dd>
          <dt>Completed probes</dt><dd>{summary.jobs.succeeded ?? 0}</dd></dl>
      </section>
      <section aria-labelledby="offering"><h2 id="offering">Sample offering workload</h2>
        {summary.offerings.length > 0 ? <table><caption>Synthetic incidents and cases</caption>
          <thead><tr><th scope="col">Offering</th><th scope="col">Open</th><th scope="col">Total</th></tr></thead>
          <tbody>{summary.offerings.map(row => <tr key={row.name}><th scope="row">{row.name}</th><td>{row.open}</td><td>{row.total}</td></tr>)}</tbody>
        </table> : <p>No synthetic offerings are loaded.</p>}
      </section>
    </> : <p role="status">The baseline API is unavailable. Check the service health and refresh.</p>}
  </main>
  </div>;
}
