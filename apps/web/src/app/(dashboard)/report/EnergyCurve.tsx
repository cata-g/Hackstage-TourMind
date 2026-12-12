"use client";
// The energy curve (20 §4.2): reaction over the concert in minutes, one series on one axis (0–1). Windows without
// sources break the line (never drawn as zero); the band around it is wider where confidence is lower; the songs
// sit as bands under the axis with their names; the 3 peaks are marked and open the clips of the moment.
import { useMemo, useState } from "react";
import { WINDOW_S, bandHalfWidth, clock, minuteOf, segments, type TimelinePoint } from "./chart";
import { CONFIDENCE_RO, decimal } from "./format";
import styles from "./report.module.css";
import type { ReportPeak, ReportSong } from "./types";

const W = 1100;
const PLOT_H = 220;
const PAD = { top: 44, right: 16, left: 36 };
const LABEL_W = 120; // room for „Oraș de noapte · min 52” at 11px
const LANE_H = 18;
const AXIS_H = 22;
const H = PAD.top + PLOT_H + AXIS_H + 2 * LANE_H + 8;

export function EnergyCurve({ timeline, songs, peaks, onPeak }: {
  timeline: TimelinePoint[];
  songs: ReportSong[];
  peaks: ReportPeak[];
  onPeak?: (peak: ReportPeak) => void; // absent for the label: the peaks are shown, the clips are not
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  const geo = useMemo(() => {
    const end = Math.max(WINDOW_S, ...timeline.map((p) => p.t + WINDOW_S), ...songs.map((s) => s.end_t ?? 0));
    const plotW = W - PAD.left - PAD.right;
    const x = (t: number) => PAD.left + (t / end) * plotW;
    const y = (r: number) => PAD.top + PLOT_H - Math.max(0, Math.min(1, r)) * PLOT_H;
    const mid = (p: TimelinePoint) => x(p.t + WINDOW_S / 2);
    const parts = segments(timeline).map((seg) => {
      const line = seg.map((p) => `${mid(p).toFixed(1)},${y(p.reaction!).toFixed(1)}`).join(" ");
      const upper = seg.map((p) => `${mid(p).toFixed(1)},${y(p.reaction! + (bandHalfWidth(p.confidence) ?? 0)).toFixed(1)}`);
      const lower = seg.map((p) => `${mid(p).toFixed(1)},${y(p.reaction! - (bandHalfWidth(p.confidence) ?? 0)).toFixed(1)}`);
      return { seg, line, band: [...upper, ...lower.reverse()].join(" ") };
    });
    const step = end <= 900 ? 1 : end <= 3600 ? 5 : 10; // minutes between ticks
    const ticks: number[] = [];
    for (let m = 0; m * 60 <= end; m += step) ticks.push(m);
    return { end, plotW, x, y, mid, parts, ticks };
  }, [timeline, songs]);

  // a window belongs to the song when start_t <= t < end_t (the rule of reaction_timeline)
  const titleAt = (t: number) =>
    songs.find((s) => s.start_t != null && s.end_t != null && t >= s.start_t && t < s.end_t)?.title ?? null;

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const t = ((e.clientX - box.left) / box.width) * geo.end;
    let best = 0;
    for (let i = 1; i < timeline.length; i++) if (Math.abs(timeline[i].t - t) < Math.abs(timeline[best].t - t)) best = i;
    setHover(timeline.length ? best : null);
  };

  if (timeline.length === 0) return <p className="muted">Concertul nu are încă o curbă de reacție.</p>;
  const h = hover == null ? null : timeline[hover];
  const axisY = PAD.top + PLOT_H;
  const top = peaks[0];
  // peak labels: kept inside the plot at the edges, and lifted one row when two would overlap
  const labels = peaks.map((p) => ({ p, cx: geo.x(p.t + WINDOW_S / 2), row: 0 })).sort((a, b) => a.cx - b.cx);
  labels.forEach((l, i) => {
    const prev = labels[i - 1];
    if (prev && l.cx - prev.cx < LABEL_W && prev.row === 0) l.row = 1;
  });
  const rowOf = new Map(labels.map((l) => [l.p.t, l.row]));
  const anchor = (cx: number) => (cx > W - PAD.right - LABEL_W / 2 ? "end" : cx < PAD.left + LABEL_W / 2 ? "start" : "middle");

  return (
    <div className={styles.chart}>
      <div className={styles.chartHead}>
        <ul className={styles.chartLegend}>
          <li><i className={styles.swatchLine} /> reacția publicului (0–1), pe ferestre de 10 s</li>
          <li><i className={styles.swatchBand} /> banda de încredere: mai lată unde sunt mai puține surse</li>
          <li><i className={styles.swatchGap} /> întrerupere: fără surse în acel moment</li>
        </ul>
        <button type="button" className={styles.linkButton} onClick={() => setAsTable((v) => !v)}>
          {asTable ? "Grafic" : "Tabel"}
        </button>
      </div>
      {asTable ? (
        <div className={styles.tableScroll}>
          <table className={styles.table} data-testid="curve-table">
            <thead><tr><th>Minutul</th><th>Piesa</th><th>Reacția</th><th>Surse</th><th>Încredere</th></tr></thead>
            <tbody>
              {timeline.filter((p) => p.reaction != null).map((p) => (
                <tr key={p.t}>
                  <td>{clock(p.t)}</td><td>{titleAt(p.t) ?? "între piese"}</td><td>{decimal(p.reaction!)}</td>
                  <td>{p.n_sources}</td><td>{CONFIDENCE_RO[p.confidence]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className={styles.scrollX}>
          <svg viewBox={`0 0 ${W} ${H}`} className={styles.curveSvg} data-testid="energy-curve" role="img"
            aria-label={top ? `Curba de energie; vârful cel mai înalt: ${top.song ?? "între piese"}, minutul ${minuteOf(top.t)}, reacție ${decimal(top.reaction)}` : "Curba de energie"}>
            {[0, 0.25, 0.5, 0.75, 1].map((r) => (
              <g key={r}>
                <line x1={PAD.left} x2={W - PAD.right} y1={geo.y(r)} y2={geo.y(r)} className={styles.grid} />
                <text x={PAD.left - 6} y={geo.y(r) + 4} textAnchor="end" className={styles.axis}>{decimal(r, r % 0.5 ? 2 : 1)}</text>
              </g>
            ))}
            {geo.ticks.map((m) => (
              <text key={m} x={geo.x(m * 60)} y={axisY + 15} textAnchor="middle" className={styles.axis}>{m === 0 ? "0 min" : m}</text>
            ))}
            {geo.parts.map(({ seg, band }) => (
              <polygon key={`b${seg[0].t}`} points={band} className={styles.band} data-testid="curve-band" />
            ))}
            {geo.parts.map(({ seg, line }) => (
              <polyline key={`l${seg[0].t}`} points={line} className={styles.line} data-testid="curve-segment"
                data-start={seg[0].t} data-end={seg[seg.length - 1].t} />
            ))}
            {songs.map((s, i) => s.start_t == null || s.end_t == null ? null : (
              <g key={s.position} data-testid="song-band" data-title={s.title}>
                <rect x={geo.x(s.start_t)} y={axisY + AXIS_H + (i % 2) * LANE_H} width={Math.max(1, geo.x(s.end_t) - geo.x(s.start_t))}
                  height={LANE_H - 4} rx={3} className={styles.songBand} />
                <text x={geo.x(s.start_t) + 4} y={axisY + AXIS_H + (i % 2) * LANE_H + 10.5} className={styles.songBandLabel}>{s.title}</text>
              </g>
            ))}
            <rect x={PAD.left} y={PAD.top} width={geo.plotW} height={PLOT_H} fill="transparent"
              onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
            {h && (
              <g pointerEvents="none">
                <line x1={geo.mid(h)} x2={geo.mid(h)} y1={PAD.top} y2={axisY} className={styles.crosshair} />
                {h.reaction != null && <circle cx={geo.mid(h)} cy={geo.y(h.reaction)} r={4} className={styles.marker} />}
              </g>
            )}
            {peaks.map((p, i) => {
              const cx = geo.x(p.t + WINDOW_S / 2);
              const cy = geo.y(p.reaction);
              const label = `${p.song ?? "între piese"} · min ${minuteOf(p.t)}`;
              const open = onPeak ? () => onPeak(p) : undefined;
              return (
                <g key={p.t} data-testid={`peak-${i + 1}`} data-t={p.t} className={onPeak ? styles.peakButton : undefined}
                  role={onPeak ? "button" : undefined} tabIndex={onPeak ? 0 : undefined}
                  aria-label={onPeak ? `Clipurile din ${label}` : label} onClick={open}
                  onKeyDown={(e) => { if (open && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(); } }}>
                  <circle cx={cx} cy={cy} r={14} fill="transparent" />
                  <circle cx={cx} cy={cy} r={6} className={styles.peak} />
                  <text x={cx} y={cy - 12 - 14 * (rowOf.get(p.t) ?? 0)} textAnchor={anchor(cx)} className={styles.peakLabel}>{label}</text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
      {h && !asTable && (
        <div className={styles.tooltip} role="status">
          <strong>min {clock(h.t)}</strong> · {titleAt(h.t) ?? "între piese"} ·{" "}
          {h.reaction == null ? "fără surse" : <>reacție {decimal(h.reaction)} · {CONFIDENCE_RO[h.confidence]} ({h.n_sources} surse)</>}
        </div>
      )}
    </div>
  );
}
