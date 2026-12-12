// Reaction per song (20 §4.3): horizontal bars in setlist order, the value at the tip, a dashed line for the mean of
// the night. Songs with fewer than 3 participants are grey and say „date insuficiente” instead of a value.
import { decimal } from "./format";
import styles from "./report.module.css";
import type { ReportSong } from "./types";

export function SongBars({ songs, mean }: { songs: ReportSong[]; mean: number | null }) {
  return (
    <div className={styles.bars} data-testid="song-bars">
      <div className={styles.barsInner}>
      {mean != null && (
        <div className={styles.meanLine} style={{ left: `calc(var(--bar-label) + (100% - var(--bar-label) - var(--bar-value)) * ${mean})` }}
          data-testid="mean-line" data-value={mean}>
          <span>media serii {decimal(mean)}</span>
        </div>
      )}
      <ol className={styles.barList}>
        {songs.map((s) => {
          const grey = s.insufficient || s.mean == null;
          return (
            <li key={s.position} className={styles.barRow} data-testid={`song-bar-${s.position}`} data-title={s.title}
              data-insufficient={grey ? "true" : "false"} data-value={s.mean ?? ""}>
              <span className={styles.barName}><span className="muted">{s.position}.</span> {s.title}</span>
              <span className={styles.barTrack}>
                {s.mean != null && <span className={grey ? styles.barFillGrey : styles.barFill} style={{ width: `${s.mean * 100}%` }} />}
              </span>
              <span className={grey ? styles.barValueGrey : styles.barValue}>{grey ? "date insuficiente" : decimal(s.mean!)}</span>
            </li>
          );
        })}
      </ol>
      </div>
    </div>
  );
}
