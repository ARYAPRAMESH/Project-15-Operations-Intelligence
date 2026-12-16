import Link from "next/link";
import { redirect } from "next/navigation";
import { api, flash, load } from "../../_lib/api";
import { BarChart } from "../../_components/charts";
import { Badge, Card, Empty, Flash, Kpi, PageHeader, SyntheticNotice, Unavailable, fmtDate, fmtNum } from "../../_components/ui";

export const metadata = { title: "Data intake" };

async function uploadFile(formData: FormData) {
  "use server";
  const file = formData.get("file");
  if (!(file instanceof File) || file.size === 0) redirect("/intake?error=NO_FILE&msg=Choose%20a%20CSV%20or%20XLSX%20file.");
  const form = new FormData();
  form.set("profile_id", String(formData.get("profile_id")));
  form.set("cutoff", `${formData.get("cutoff")}:00Z`);
  if (formData.get("coverage_from")) form.set("coverage_from", `${formData.get("coverage_from")}:00Z`);
  form.set("file", file, file.name);
  const result = await api<{ id: string; rows: number; valid: number }>("/api/v1/intake/batches", { form });
  if (result.ok) redirect(`/intake/${result.data.id}?ok=${encodeURIComponent(`${result.data.rows} rows staged — review the preview before committing.`)}`);
  redirect(flash("/intake", result, ""));
}

const STATE_TONE: Record<string, string> = { committed: "ok", committing: "info", staged: "info", failed: "bad" };

export default async function Intake({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const sp = await searchParams;
  const [profiles, batches, recon] = await Promise.all([load("/api/v1/intake/profiles"), load("/api/v1/intake/batches?limit=25"), load("/api/v1/intake/reconciliation")]);
  if (!profiles.ok) return <><PageHeader eyebrow="Operational data" title="Data intake" /><Unavailable error={profiles.error} /></>;
  const items = batches.ok ? batches.data.items : [];
  const committed = items.filter((b: any) => b.counts);
  const totals = committed.reduce((a: any, b: any) => { for (const [k, v] of Object.entries(b.counts)) a[k] = (a[k] ?? 0) + (v as number); return a; }, {} as Record<string, number>);
  const cutoffDefault = new Date(Date.now() - 60_000).toISOString().slice(0, 16); // UTC, matches the ":00Z" suffix on submit
  const defaultProfile = profiles.data.items.find((p: any) => p.record_type !== "event")?.id;
  return (
    <>
      <PageHeader eyebrow="Operational data" title="Data intake">
        Upload synthetic CSV or XLSX extracts through a versioned mapping profile. Every file is staged and previewed first;
        nothing changes until you commit, and every row is reconciled to an outcome.
      </PageHeader>
      <SyntheticNotice>Synthetic data only. Do not upload customer, employee or production records into this environment.</SyntheticNotice>
      <Flash searchParams={Promise.resolve(sp)} />
      <div className="grid g4 section">
        <Kpi label="Batches loaded" value={fmtNum(committed.length)} icon="upload" foot={`${items.length} recent batches`} />
        <Kpi label="Rows accepted" value={fmtNum(totals.accepted ?? 0)} icon="check" tone="teal" foot={`${fmtNum(totals.replayed ?? 0)} replays ignored safely`} />
        <Kpi label="Rows rejected" value={fmtNum(totals.rejected ?? 0)} icon="alert" tone="rose" foot="With a recorded reason each" />
        <Kpi label="Held conflicts" value={recon.ok ? fmtNum(recon.data.conflicts.length) : "—"} icon="flag" tone="amber" foot={<Link href="/quality">Review in Data quality</Link>} />
      </div>
      <div className="grid g-main">
        <Card flush title="Recent batches" sub="Staged, committing and committed uploads with their reconciled outcome">
          {items.length === 0 ? <Empty title="No uploads yet" icon="upload">Use the form to stage your first file.</Empty> : (
            <div className="table-wrap"><table className="data">
              <thead><tr><th>File</th><th>Profile</th><th>State</th><th className="num">Rows</th><th>Outcome</th><th>Cut-off</th></tr></thead>
              <tbody>{items.map((b: any) => (
                <tr key={b.id}>
                  <th scope="row"><Link href={`/intake/${b.id}`}>{b.filename}</Link><span className="cell-sub">{b.created_by ?? "System seed"} · {fmtDate(b.created_at, true)}</span></th>
                  <td>{b.profile_name}<span className="cell-sub">v{b.profile_version} · {b.source_kind}</span></td>
                  <td><Badge tone={STATE_TONE[b.state]}>{b.state}</Badge></td>
                  <td className="num">{fmtNum(b.row_count)}</td>
                  <td className="small">{b.counts ? Object.entries(b.counts).filter(([, v]) => (v as number) > 0).map(([k, v]) => `${v} ${k}`).join(" · ") : "Awaiting commit"}</td>
                  <td className="nowrap small">{fmtDate(b.cutoff, true)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </Card>
        <div className="stack">
          <Card title="Stage a file" sub="CSV (UTF-8) or XLSX, up to 5 MB">
            <form action={uploadFile} className="form">
              <label className="field">Import profile<select name="profile_id" required defaultValue={defaultProfile}>{profiles.data.items.map((p: any) => <option key={p.id} value={p.id}>{p.name} (v{p.current_version})</option>)}</select></label>
              <label className="field">Source cut-off (UTC)<span className="hint">Rows updated after this time are rejected as after-cutoff</span><input type="datetime-local" name="cutoff" required defaultValue={cutoffDefault} /></label>
              <label className="field">Event coverage from (UTC) <span className="hint">Optional, event files only</span><input type="datetime-local" name="coverage_from" /></label>
              <label className="field">File<input type="file" name="file" required accept=".csv,.xlsx" /></label>
              <button className="btn btn-primary" type="submit">Upload and preview</button>
            </form>
          </Card>
          <Card title="Outcome mix" sub="All committed batches">
            <BarChart label="Row outcomes across committed batches" height={170}
              data={[{ label: "Accepted", value: totals.accepted ?? 0, color: "#0f9d8a" }, { label: "Replayed", value: totals.replayed ?? 0, color: "#64748b" },
                { label: "History", value: totals.historical ?? 0, color: "#7c3aed" }, { label: "Held", value: totals.conflicting ?? 0, color: "#d97706" },
                { label: "Rejected", value: totals.rejected ?? 0, color: "#e11d48" }]} format={(v) => fmtNum(v)} />
          </Card>
          <Card title="Import profiles" sub="Versioned column mappings">
            <ul className="list">{profiles.data.items.map((p: any) => (
              <li key={p.id}><span><b>{p.name}</b><span className="cell-sub">{p.record_type.replace("_", " ")} · {p.namespace} · {Object.keys(p.mapping).length} mapped fields</span></span><Badge tone="info">v{p.current_version}</Badge></li>
            ))}</ul>
          </Card>
        </div>
      </div>
    </>
  );
}
