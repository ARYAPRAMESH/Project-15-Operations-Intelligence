/* Lightweight, accessible SVG charts (server-rendered, no chart library).
   Every chart carries a text alternative; values always come from the API. */

export const PALETTE = ["#2563eb", "#0f9d8a", "#7c3aed", "#d97706", "#e11d48", "#0891b2", "#65a30d", "#64748b"];

export function Sparkline({ values, color = "#2563eb", width = 120, height = 34, label }: { values: (number | null)[]; color?: string; width?: number; height?: number; label?: string }) {
  const nums = values.map((v) => (v === null ? null : v));
  const present = nums.filter((v): v is number => v !== null);
  if (present.length < 2) return <svg width={width} height={height} role="img" aria-label={label ?? "insufficient data"} />;
  const max = Math.max(...present), min = Math.min(...present);
  const span = max - min || 1;
  const step = width / (nums.length - 1);
  const pts = nums.map((v, i) => (v === null ? null : [i * step, height - 3 - ((v - min) / span) * (height - 6)] as const));
  const d = pts.reduce((acc, p, i) => (p ? `${acc}${acc && pts[i - 1] ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}` : acc), "");
  const last = pts.filter(Boolean).at(-1)!;
  const area = `${d}L${last[0].toFixed(1)},${height}L${(pts.find(Boolean)![0]).toFixed(1)},${height}Z`;
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label ?? `trend ${present.join(", ")}`}>
      <path d={area} fill={color} opacity={0.1} />
      <path d={d} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={last[0]} cy={last[1]} r={2.8} fill={color} />
    </svg>
  );
}

type Series = { name: string; values: (number | null)[]; color?: string; dashed?: boolean };

export function LineChart({ labels, series, height = 220, label, yFormat = (v: number) => String(Math.round(v)), yMax }: { labels: string[]; series: Series[]; height?: number; label: string; yFormat?: (v: number) => string; yMax?: number }) {
  const W = 640, H = height, L = 40, R = 12, T = 12, B = 28;
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const max = yMax ?? Math.max(1, ...all) * 1.1;
  const x = (i: number) => L + (labels.length <= 1 ? 0 : (i * (W - L - R)) / (labels.length - 1));
  const y = (v: number) => T + (H - T - B) * (1 - v / max);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {ticks.map((t, i) => (
          <g key={i}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#e8edf3" />
            <text x={L - 6} y={y(t) + 4} fontSize="10" textAnchor="end" fill="#94a3b8">{yFormat(t)}</text></g>
        ))}
        {labels.map((lab, i) => (i % Math.ceil(labels.length / 8) === 0 || i === labels.length - 1) && (
          <text key={i} x={x(i)} y={H - 8} fontSize="10" textAnchor="middle" fill="#94a3b8">{lab}</text>
        ))}
        {series.map((s, si) => {
          const color = s.color ?? PALETTE[si];
          let d = "";
          s.values.forEach((v, i) => { if (v === null) return; d += `${d && s.values[i - 1] !== null ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; });
          return (
            <g key={s.name}>
              <path d={d} fill="none" stroke={color} strokeWidth={2.2} strokeDasharray={s.dashed ? "5 4" : undefined} strokeLinejoin="round" />
              {s.values.map((v, i) => v !== null && <circle key={i} cx={x(i)} cy={y(v)} r={2.6} fill="#fff" stroke={color} strokeWidth={1.6}><title>{`${s.name} · ${labels[i]}: ${yFormat(v)}`}</title></circle>)}
            </g>
          );
        })}
      </svg>
      <figcaption className="legend">{series.map((s, i) => <span key={s.name}><i style={{ background: s.color ?? PALETTE[i] }} />{s.name}</span>)}</figcaption>
    </figure>
  );
}

export function BarChart({ data, height = 200, label, color = "#2563eb", format = (v: number) => String(v) }: { data: { label: string; value: number | null; color?: string }[]; height?: number; label: string; color?: string; format?: (v: number) => string }) {
  const W = 640, H = height, L = 8, R = 8, T = 18, B = 34;
  const max = Math.max(1, ...data.map((d) => d.value ?? 0));
  const bw = (W - L - R) / Math.max(1, data.length);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} stroke="#e3e8ef" />
      {data.map((d, i) => {
        const h = d.value === null ? 0 : ((H - T - B) * d.value) / max;
        const cx = L + i * bw + bw / 2;
        return (
          <g key={i}>
            {d.value === null
              ? <text x={cx} y={H - B - 6} fontSize="10" textAnchor="middle" fill="#94a3b8">n/a</text>
              : <rect x={cx - Math.min(28, bw * 0.32)} y={H - B - h} width={Math.min(56, bw * 0.64)} height={Math.max(h, 1)} rx={4} fill={d.color ?? color}><title>{`${d.label}: ${format(d.value)}`}</title></rect>}
            {d.value !== null && <text x={cx} y={H - B - h - 5} fontSize="10.5" textAnchor="middle" fill="#334155" fontWeight="600">{format(d.value)}</text>}
            <text x={cx} y={H - 14} fontSize="10.5" textAnchor="middle" fill="#64748b">{d.label.length > 14 ? `${d.label.slice(0, 13)}…` : d.label}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function Donut({ value, total, label, color = "#0f9d8a", size = 120, center }: { value: number | null; total: number | null; label: string; color?: string; size?: number; center?: string }) {
  const r = 46, c = 2 * Math.PI * r;
  const frac = value !== null && total ? Math.max(0, Math.min(1, value / total)) : 0;
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" role="img" aria-label={label}>
      <circle cx="60" cy="60" r={r} fill="none" stroke="#eef2f6" strokeWidth="12" />
      {total ? <circle cx="60" cy="60" r={r} fill="none" stroke={color} strokeWidth="12" strokeDasharray={`${frac * c} ${c}`} strokeLinecap="round" transform="rotate(-90 60 60)" /> : null}
      <text x="60" y="58" textAnchor="middle" fontSize="20" fontWeight="700" fill="#0f1c2e">{center ?? (total ? `${Math.round(frac * 100)}%` : "n/a")}</text>
      <text x="60" y="76" textAnchor="middle" fontSize="10" fill="#64748b">{total ? `${value} of ${total}` : "no eligible data"}</text>
    </svg>
  );
}

export function StackedBar({ segments, label, unit = "" }: { segments: { label: string; value: number; color: string }[]; label: string; unit?: string }) {
  const total = segments.reduce((a, s) => a + s.value, 0);
  return (
    <div>
      <div role="img" aria-label={`${label}: ${segments.map((s) => `${s.label} ${s.value}${unit}`).join(", ")}`}
        style={{ display: "flex", height: 14, borderRadius: 999, overflow: "hidden", background: "#eef2f6" }}>
        {total > 0 && segments.map((s) => s.value > 0 && <span key={s.label} title={`${s.label}: ${s.value}${unit}`} style={{ width: `${(100 * s.value) / total}%`, background: s.color }} />)}
      </div>
      <div className="legend">{segments.map((s) => <span key={s.label}><i style={{ background: s.color }} />{s.label} · {s.value}{unit}</span>)}</div>
    </div>
  );
}

export function Meter({ value, max = 1, color = "#2563eb", label }: { value: number | null; max?: number; color?: string; label: string }) {
  const pct = value === null ? 0 : Math.max(0, Math.min(100, (100 * value) / max));
  return <div className="progress" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value ?? undefined}><span style={{ width: `${pct}%`, background: color }} /></div>;
}
