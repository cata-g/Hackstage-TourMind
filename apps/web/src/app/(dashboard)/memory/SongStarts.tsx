"use client";
// Song starts on the concert axis, entered by hand when there is no seed and no capture time (10 §8.4, TMI-08).
import { useEffect, useState } from "react";
import type { SongCoverage } from "./types";
import styles from "./memory.module.css";

export function SongStarts({ songs, saving, onSave }: {
  songs: SongCoverage[];
  saving: boolean;
  onSave: (starts: { position: number; song_id: string; start_t: number }[]) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>({});

  useEffect(() => {
    setValues(Object.fromEntries(songs.map((s) => [s.song_id, s.start_t == null ? "" : String(s.start_t)])));
  }, [songs]);

  const parsed = songs.map((s) => ({ song: s, start: values[s.song_id] === "" ? NaN : Number(values[s.song_id]) }));
  const valid = parsed.length > 0 && parsed.every((p) => Number.isFinite(p.start) && p.start >= 0);

  return (
    <section className={styles.section} aria-labelledby="starts-title">
      <h2 id="starts-title">Începutul pieselor</h2>
      {songs.length === 0 ? (
        <p className="muted">Concertul nu are piese cântate înregistrate.</p>
      ) : (
        <form className={styles.form} onSubmit={(e) => {
          e.preventDefault();
          if (valid) onSave(parsed.map((p) => ({ position: p.song.position, song_id: p.song.song_id, start_t: p.start })));
        }}>
          <p className={styles.hint}>Secunde de la urcarea trupei pe scenă. Materialele deja plasate se mută odată cu ele.</p>
          {songs.map((s) => (
            <label key={s.song_id} className={styles.formRow}>
              <span>{s.position}. {s.title}</span>
              <input type="number" min={0} step="0.1" inputMode="decimal" value={values[s.song_id] ?? ""}
                aria-label={`Început ${s.title} (secunde)`}
                onChange={(e) => setValues((v) => ({ ...v, [s.song_id]: e.target.value }))} />
            </label>
          ))}
          <div>
            <button type="submit" className="button" disabled={!valid || saving}>
              {saving ? "Se salvează…" : "Salvează începuturile"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
