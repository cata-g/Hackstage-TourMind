"use client";
// Media of the concert with filters and, for the tour manager, the "Ascunde" switch (10 §14, 01 §7).
import { StatusPill, type Status } from "@/components/StatusPill";
import { ERROR_LABELS, SOURCE_LABELS, STATUS_LABELS, type MediaItem, type SongCoverage } from "./types";
import { mmss } from "./format";
import styles from "./memory.module.css";

export interface Filters {
  status: string;
  source: string;
  song_id: string;
}

const PILL: Record<MediaItem["status"], Status> = {
  placed: "green", processing: "yellow", uploaded: "yellow", unplaced: "yellow", failed: "red", duplicate: "grey",
};

export function MediaTable({ media, songs, filters, onFilters, canHide, onToggleHidden, busyId }: {
  media: MediaItem[];
  songs: SongCoverage[];
  filters: Filters;
  onFilters: (next: Filters) => void;
  canHide: boolean;
  onToggleHidden: (item: MediaItem) => void;
  busyId: string | null;
}) {
  const set = (key: keyof Filters) => (e: React.ChangeEvent<HTMLSelectElement>) => onFilters({ ...filters, [key]: e.target.value });
  return (
    <section className={styles.section} aria-labelledby="media-title">
      <h2 id="media-title">Materiale</h2>
      <div className={styles.filters}>
        <label>
          <span className="visually-hidden">Stare</span>
          <select value={filters.status} onChange={set("status")} aria-label="Filtru după stare">
            <option value="">Toate stările</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label>
          <span className="visually-hidden">Sursă</span>
          <select value={filters.source} onChange={set("source")} aria-label="Filtru după sursă">
            <option value="">Toate sursele</option>
            {Object.entries(SOURCE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {songs.length > 0 && (
          <label>
            <span className="visually-hidden">Piesă</span>
            <select value={filters.song_id} onChange={set("song_id")} aria-label="Filtru după piesă">
              <option value="">Toate piesele</option>
              {songs.map((s) => <option key={s.song_id} value={s.song_id}>{s.position}. {s.title}</option>)}
            </select>
          </label>
        )}
      </div>
      {media.length === 0 ? (
        <p className="muted" data-testid="media-empty">Niciun material pentru filtrele alese.</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table} data-testid="media-table">
            <thead>
              <tr>
                <th scope="col">Previzualizare</th><th scope="col">Tip</th><th scope="col">Sursă</th>
                <th scope="col">Stare</th><th scope="col">Piesa</th><th scope="col">Moment</th>
                <th scope="col">Încredere</th>{canHide && <th scope="col">Vizibil în montaj</th>}
              </tr>
            </thead>
            <tbody>
              {media.map((m) => (
                <tr key={m.id} data-hidden={m.hidden} data-testid="media-row">
                  <td>{m.preview_url ? <img className={styles.thumb} src={m.preview_url} alt="" loading="lazy" /> : <div className={styles.thumbEmpty} aria-hidden />}</td>
                  <td>{m.type === "video" ? "Clip" : "Poză"}</td>
                  <td>{SOURCE_LABELS[m.source]}</td>
                  <td>
                    <StatusPill status={PILL[m.status]} label={STATUS_LABELS[m.status]} />
                    {m.error && <div className="muted">{ERROR_LABELS[m.error] ?? m.error}</div>}
                  </td>
                  <td>{m.song_title ?? "–"}</td>
                  <td>{mmss(m.concert_offset_s)}</td>
                  <td>{m.sync_confidence == null ? "–" : m.sync_confidence.toFixed(2)}</td>
                  {canHide && (
                    <td>
                      <button type="button" className="button" disabled={busyId === m.id} aria-pressed={m.hidden}
                        onClick={() => onToggleHidden(m)}>
                        {m.hidden ? "Arată" : "Ascunde"}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
