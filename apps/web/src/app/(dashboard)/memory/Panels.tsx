// Processing figures and per-song coverage (10 §14). Numbers come straight from GET /api/concerts/{id}/ingest.
import { DataLabel } from "@/components/DemoDataBadge";
import { ERROR_LABELS, type IngestPanel } from "./types";
import { mmss, num, pct } from "./format";
import styles from "./memory.module.css";

export function Figures({ panel }: { panel: IngestPanel }) {
  const f = panel.figures;
  const demo = panel.data_label === "demonstrativ";
  const errors = Object.entries(f.errors).map(([code, n]) => `${n} × ${ERROR_LABELS[code] ?? code}`);
  return (
    <section aria-label="Cifrele procesării">
      <dl className={styles.figures}>
        <div className={styles.figure}>
          <dt>Fani participanți</dt>
          <dd data-testid="fig-participants">{num(f.participants)}</dd>
        </div>
        <div className={styles.figure}>
          <dt>Fișiere</dt>
          <dd data-testid="fig-files">{demo ? "–" : num(f.files)}</dd>
          {!demo && <small>{num(f.clips)} clipuri · {num(f.photos)} poze</small>}
        </div>
        <div className={styles.figure}>
          <dt>Clipuri sincronizate</dt>
          <dd data-testid="fig-synced">{pct(f.synced_pct)}</dd>
          <small>{num(f.clips_synced)} din {num(f.clips)}</small>
        </div>
        <div className={styles.figure}>
          <dt>Poze plasate</dt>
          <dd data-testid="fig-photos">{demo ? "–" : num(f.photos_placed)}</dd>
          {!demo && <small>din {num(f.photos)}</small>}
        </div>
        <div className={styles.figure}>
          <dt>Erori</dt>
          <dd data-testid="fig-errors">{num(f.errors_total)}</dd>
          {errors.length > 0 && <small>{errors.join(" · ")}</small>}
        </div>
      </dl>
      {demo && (
        <p className={styles.hint}>
          <DataLabel dataLabel={panel.data_label} /> Cifrele vin din datele demonstrative ale concertului; nu există fișiere reale.
        </p>
      )}
    </section>
  );
}

export function Coverage({ panel }: { panel: IngestPanel }) {
  return (
    <section className={styles.section} aria-labelledby="coverage-title">
      <h2 id="coverage-title">Acoperirea pe piese</h2>
      {panel.coverage.length === 0 ? (
        <p className="muted">Nu există încă începuturi de piese pentru acest concert. Le poți introduce mai jos.</p>
      ) : (
        <ul className={styles.coverage} data-testid="coverage">
          {panel.coverage.map((song) => {
            const share = song.duration_s ? Math.min(100, (100 * song.covered_s) / song.duration_s) : 0;
            return (
              <li key={song.song_id}>
                <span>
                  {song.position}. {song.title}
                </span>
                <span className={styles.bar} role="img" aria-label={`${Math.round(share)}% din piesă acoperit`}>
                  <span style={{ width: `${share}%` }} />
                </span>
                <span className={styles.num}>
                  {song.participants} {song.participants === 1 ? "participant" : "participanți"} · {mmss(song.covered_s)} din {mmss(song.duration_s)}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
