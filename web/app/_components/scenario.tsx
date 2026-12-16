/* Shared scenario form fields and input mapping (P08). */
const z = (v: FormDataEntryValue | null) => (v ? `${v}:00Z` : undefined);

export function scenarioInputs(f: FormData) {
  const inputs: Record<string, unknown> = { offering: f.get("offering") || undefined, demand_multiplier: Number(f.get("demand_multiplier") || 1) };
  if (f.get("remove_ref")) inputs.remove = [{ staff_ref: f.get("remove_ref"), start: z(f.get("remove_start")), end: z(f.get("remove_end")) }];
  if (Number(f.get("backup_count") || 0) > 0) inputs.backup = [{ offering: f.get("offering"), start: z(f.get("remove_start")), end: z(f.get("remove_end")), count: Number(f.get("backup_count")) }];
  return inputs;
}

export function ScenarioFields({ d, defaults }: { d: any; defaults?: any }) {
  const w = d.roster_window;
  return (<>
    <label className="field">Offering<select name="offering" defaultValue={defaults?.offering ?? "identity"}>{d.offerings.map((o: any) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>
    <label className="field">Remove a specialist <span className="hint">Optional</span><select name="remove_ref" defaultValue=""><option value="">Nobody</option>{d.staff.map((s: any) => <option key={s.ref + s.offering_key} value={s.ref}>{s.display_name} ({s.offering_key})</option>)}</select></label>
    <div className="grid g2">
      <label className="field">From (UTC)<input type="datetime-local" name="remove_start" defaultValue={w ? w.start.slice(0, 16) : ""} /></label>
      <label className="field">To (UTC)<input type="datetime-local" name="remove_end" defaultValue={w ? w.end.slice(0, 16) : ""} /></label>
    </div>
    <div className="grid g2">
      <label className="field">Backup people in that window<input type="number" name="backup_count" min={0} max={5} defaultValue={0} /></label>
      <label className="field">Demand multiplier<input type="number" name="demand_multiplier" min={0.5} max={2} step={0.1} defaultValue={1} /></label>
    </div>
    <label className="field">Where do the assumptions come from?<input name="assumption_source" required minLength={5} maxLength={400} placeholder="e.g. planned leave, vendor forecast" /></label>
  </>);
}

