"use client";
// The coloured stage plot (21 §5.3). Drawn as the sound engineer at FOH sees it: the audience at the bottom, so the
// stage left of the musicians (x = 0 in stage_plot.schema.json) is on the right. Each element says its status in
// words too (label + legend + aria-label), so colour is never the only signal (00 §11). A click lists its checks.
import type { CheckStatus, PlotElement, StagePlot as Plot } from "./types";
import { metres } from "./format";
import styles from "./rider.module.css";

const PAD = 1.1; // metres around the stage, for the labels
const SCALE = 40; // px per metre in the viewBox
const STATUS_WORD: Record<CheckStatus | "none", string> = { red: "problemă gravă", yellow: "de confirmat", green: "în regulă", none: "fără verificare" };

/** „Tobe (praticabil 2×2 m)” → „Tobe”, „32 A · stânga scenei” → „32 A”: the full label is in the tooltip and the panel. */
const shortLabel = (label: string) => label.split(" (")[0].split(" · ")[0];
const SIDE_LABEL = new Set(["bass", "guitar"]);

function Mark({ e, cx, cy, width, selected, onSelect }: {
  e: PlotElement; cx: number; cy: number; width: number; selected: boolean; onSelect: (e: PlotElement) => void;
}) {
  const status = e.status ?? "none";
  const cls = `${styles.mark} ${styles[`mark_${status}`]} ${selected ? styles.markSelected : ""}`;
  const r = e.kind === "drums" ? 26 : e.kind === "monitor" || e.kind === "power" ? 13 : 18;
  const shape = e.kind === "monitor"
    ? <polygon points={`${cx - 16},${cy - 9} ${cx + 16},${cy - 9} ${cx + 11},${cy + 9} ${cx - 11},${cy + 9}`} />
    : e.kind === "power"
      ? <rect x={cx - r} y={cy - r} width={r * 2} height={r * 2} rx={3} />
      : <circle cx={cx} cy={cy} r={r} />;
  const activate = () => onSelect(e);
  // Labels, so none lands on a neighbour: musicians above; monitors, power, bass and guitar (whose monitor is right
  // above them) to the side, away from the centre; sidefills (at the edges) vertically in the margin.
  const out = cx >= width / 2 ? 1 : -1;
  const sidefill = e.id.startsWith("sidefill");
  const side = !sidefill && (e.kind === "monitor" || e.kind === "power" || SIDE_LABEL.has(e.id));
  const lx = sidefill ? cx + out * (r + 14) : side ? cx + out * (r + 8) : cx;
  const ly = side ? cy + 5 : sidefill ? cy : cy - r - 7;
  const anchor = sidefill ? "middle" : side ? (out > 0 ? "start" : "end") : "middle";
  const rotate = sidefill ? `rotate(${out * 90} ${lx} ${ly})` : undefined;
  return (
    <g className={cls} role="button" tabIndex={0} data-testid={`plot-${e.id}`} data-status={status}
      aria-label={`${e.label}: ${STATUS_WORD[status]}`} aria-pressed={selected}
      onClick={activate} onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); activate(); } }}>
      <title>{`${e.label} · ${STATUS_WORD[status]}`}</title>
      {/* invisible hit target, larger than the mark */}
      <circle cx={cx} cy={cy} r={Math.max(r, 16) + 6} className={styles.hit} />
      {shape}
      <text x={lx} y={ly} textAnchor={anchor} transform={rotate} className={styles.markLabel}>{shortLabel(e.label)}</text>
    </g>
  );
}

export function StagePlot({ plot, selected, onSelect }: {
  plot: Plot; selected: string | null; onSelect: (e: PlotElement) => void;
}) {
  const { width_m: w, depth_m: d } = plot.stage;
  const W = (w + PAD * 2) * SCALE;
  const H = (d + PAD * 2) * SCALE + 24;
  // FOH view: x mirrored (stage left on the right), y = 0 (audience edge) at the bottom
  const px = (x: number) => (PAD + (w - x)) * SCALE;
  const py = (y: number) => (PAD + (d - y)) * SCALE;
  const stageEl = plot.elements.find((e) => e.id === "stage");
  const marks = plot.elements.filter((e) => e.id !== "stage");
  const stageStatus = stageEl?.status ?? "none";
  return (
    <figure className={styles.plot} data-testid="stage-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`Planul de scenă, ${metres(w)} × ${metres(d)}`}>
        <rect x={PAD * SCALE} y={PAD * SCALE} width={w * SCALE} height={d * SCALE} rx={6}
          className={`${styles.stage} ${styles[`stage_${stageStatus}`]} ${selected === "stage" ? styles.markSelected : ""}`}
          data-testid="plot-stage" data-status={stageStatus}
          role={stageEl ? "button" : undefined} tabIndex={stageEl ? 0 : undefined}
          aria-label={stageEl ? `Scena: ${STATUS_WORD[stageStatus]}` : undefined}
          onClick={stageEl ? () => onSelect(stageEl) : undefined}
          onKeyDown={stageEl ? (k) => { if (k.key === "Enter") onSelect(stageEl); } : undefined}>
          {stageEl && <title>{`Scena · ${STATUS_WORD[stageStatus]}`}</title>}
        </rect>
        <text x={PAD * SCALE + 8} y={PAD * SCALE - 8} className={styles.axisLabel}>dreapta scenei</text>
        <text x={(PAD + w) * SCALE - 8} y={PAD * SCALE - 8} textAnchor="end" className={styles.axisLabel}>stânga scenei</text>
        <text x={W / 2} y={PAD * SCALE - 8} textAnchor="middle" className={styles.axisLabel}>{metres(w)} × {metres(d)}</text>
        {marks.map((e) => (
          <Mark key={e.id} e={e} cx={px(e.x_m)} cy={py(e.y_m)} width={W} selected={selected === e.id} onSelect={onSelect} />
        ))}
        <text x={W / 2} y={H - 8} textAnchor="middle" className={styles.audience}>PUBLIC</text>
      </svg>
      <figcaption>
        <ul className={styles.legend} aria-label="Legendă">
          {(["red", "yellow", "green", "none"] as const).map((s) => (
            <li key={s}><i className={`${styles.swatch} ${styles[`mark_${s}`]}`} aria-hidden />{STATUS_WORD[s]}</li>
          ))}
        </ul>
        <p className="muted">Văzut din sală. Click pe un element pentru verificările lui.</p>
      </figcaption>
    </figure>
  );
}
