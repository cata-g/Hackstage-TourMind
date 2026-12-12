"use client";
// Cumulative ticket sales by day against the expected curve ("curbă de vânzare estimată", an assumption, 23 §5)
// and, for the tour manager, the break-even threshold as a reference line. One y-axis (tickets).
import { useMemo, useState } from "react";
import { dayMonth, integer } from "./format";
import styles from "./radar.module.css";
import type { SalesDay } from "./types";

const W = 560;
const H = 220;
const PAD = { top: 16, right: 92, bottom: 28, left: 44 };

const LABEL_GAP = 14;

/** End labels sorted by height and pushed apart so none overlap (each stays next to its line). */
function spread<T extends { y: number }>(labels: T[]): T[] {
  const sorted = [...labels].sort((a, b) => a.y - b.y);
  for (let i = 1; i < sorted.length; i++) {
    if (sorted[i].y - sorted[i - 1].y < LABEL_GAP) sorted[i] = { ...sorted[i], y: sorted[i - 1].y + LABEL_GAP };
  }
  return sorted;
}

export function SalesChart({ days, capacity, breakEven, curveLabel }: {
  days: SalesDay[];
  capacity: number;
  breakEven?: number | null;
  curveLabel: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  const geo = useMemo(() => {
    const max = Math.max(capacity, breakEven ?? 0, ...days.map((d) => Math.max(d.cumulative, d.expected_cumulative ?? 0)));
    const plotW = W - PAD.left - PAD.right;
    const plotH = H - PAD.top - PAD.bottom;
    const x = (i: number) => PAD.left + (days.length > 1 ? (i / (days.length - 1)) * plotW : plotW / 2);
    const y = (v: number) => PAD.top + plotH - (v / max) * plotH;
    const line = (pick: (d: SalesDay) => number | null) =>
      days.flatMap((d, i) => (pick(d) == null ? [] : [`${x(i).toFixed(1)},${y(pick(d)!).toFixed(1)}`])).join(" ");
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * max));
    return { x, y, ticks, sold: line((d) => d.cumulative), expected: line((d) => d.expected_cumulative), plotW };
  }, [days, capacity, breakEven]);

  if (days.length === 0) return <p className="muted">Fără date de vânzare.</p>;
  const last = days[days.length - 1];
  const lastI = days.length - 1;
  const endLabels = spread([
    ...(breakEven != null ? [{ key: "ref", y: geo.y(breakEven), text: `prag ${integer(breakEven)}`, cls: styles.refLabel }] : []),
    ...(last.expected_cumulative != null
      ? [{ key: "exp", y: geo.y(last.expected_cumulative), text: `așteptat ${integer(last.expected_cumulative)}`, cls: styles.directLabel }]
      : []),
    { key: "sold", y: geo.y(last.cumulative), text: `vândut ${integer(last.cumulative)}`, cls: styles.directLabel },
  ]);

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const rel = ((e.clientX - box.left) / box.width) * geo.plotW;
    setHover(Math.max(0, Math.min(lastI, Math.round((rel / geo.plotW) * lastI))));
  };
  const h = hover == null ? null : days[hover];

  return (
    <div className={styles.chart}>
      <div className={styles.chartHead}>
        <ul className={styles.chartLegend}>
          <li><i className={styles.swatchSold} /> vândute (cumulat)</li>
          <li><i className={styles.swatchExpected} /> {curveLabel}</li>
          {breakEven != null && <li><i className={styles.swatchRef} /> prag de break-even</li>}
        </ul>
        <button type="button" className={styles.linkButton} onClick={() => setAsTable((v) => !v)}>
          {asTable ? "Grafic" : "Tabel"}
        </button>
      </div>
      {asTable ? (
        <table className={styles.table} data-testid="sales-table">
          <thead><tr><th>Ziua</th><th>Vândute în ziua</th><th>Cumulat</th><th>Așteptat</th></tr></thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.date}>
                <td>{dayMonth(d.date)}</td><td>{integer(d.sold)}</td><td>{integer(d.cumulative)}</td>
                <td>{d.expected_cumulative == null ? "–" : integer(d.expected_cumulative)}</td>
              </tr>
            ))}
          </tbody>
          {breakEven != null && <tfoot><tr><td colSpan={4}>Prag de break-even: {integer(breakEven)} bilete</td></tr></tfoot>}
        </table>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} className={styles.chartSvg} data-testid="sales-chart"
          aria-label={`Vânzări cumulate: ${integer(last.cumulative)} bilete la ${dayMonth(last.date)}`}>
          {geo.ticks.map((t) => (
            <g key={t}>
              <line x1={PAD.left} x2={W - PAD.right} y1={geo.y(t)} y2={geo.y(t)} className={styles.grid} />
              <text x={PAD.left - 6} y={geo.y(t) + 4} textAnchor="end" className={styles.axis}>{integer(t)}</text>
            </g>
          ))}
          <text x={PAD.left} y={H - 8} className={styles.axis}>{dayMonth(days[0].date)}</text>
          <text x={W - PAD.right} y={H - 8} textAnchor="end" className={styles.axis}>{dayMonth(last.date)}</text>
          {breakEven != null && (
            <g data-testid="break-even-line">
              <line x1={PAD.left} x2={W - PAD.right} y1={geo.y(breakEven)} y2={geo.y(breakEven)} className={styles.refLine} />
            </g>
          )}
          <polyline points={geo.expected} className={styles.lineExpected} />
          <polyline points={geo.sold} className={styles.lineSold} />
          {endLabels.map((l) => (
            <text key={l.key} x={W - PAD.right + 6} y={l.y + 4} className={l.cls}>{l.text}</text>
          ))}
          {h && (
            <g pointerEvents="none">
              <line x1={geo.x(hover!)} x2={geo.x(hover!)} y1={PAD.top} y2={H - PAD.bottom} className={styles.crosshair} />
              <circle cx={geo.x(hover!)} cy={geo.y(h.cumulative)} r={4} className={styles.markerSold} />
              {h.expected_cumulative != null && (
                <circle cx={geo.x(hover!)} cy={geo.y(h.expected_cumulative)} r={4} className={styles.markerExpected} />
              )}
            </g>
          )}
          <rect x={PAD.left} y={PAD.top} width={geo.plotW} height={H - PAD.top - PAD.bottom} fill="transparent"
            onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
        </svg>
      )}
      {h && !asTable && (
        <div className={styles.tooltip} role="status">
          <strong>{dayMonth(h.date)}</strong> · vândute {integer(h.cumulative)}
          {h.expected_cumulative != null && <> · așteptat {integer(h.expected_cumulative)}</>}
          {breakEven != null && <> · prag {integer(breakEven)}</>}
        </div>
      )}
    </div>
  );
}
