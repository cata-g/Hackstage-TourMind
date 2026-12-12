"use client";
// The clips of a peak (20 §4.2): every clip starts at the second of the peak (`#t=` on the media URL). The tour
// manager gets all clips, the artist only those with the optional consent: the API filters (01 §5).
import { useEffect, useRef, useState } from "react";
import { apiJson } from "@/lib/api";
import { clock, minuteOf } from "./chart";
import { decimal } from "./format";
import styles from "./report.module.css";
import type { MomentClips, ReportPeak } from "./types";

export function clipSrc(url: string, startS: number): string {
  return `${url}#t=${startS.toFixed(1)}`;
}

export function MomentModal({ concertId, peak, onClose }: { concertId: string; peak: ReportPeak; onClose: () => void }) {
  const [data, setData] = useState<MomentClips | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal?.();
    let alive = true;
    apiJson<MomentClips>(`/api/concerts/${concertId}/moments?t=${peak.t}`)
      .then((d) => { if (alive) setData(d); })
      .catch(() => { if (alive) setError("Nu pot încărca clipurile acestui moment."); });
    return () => { alive = false; };
  }, [concertId, peak.t]);

  return (
    <dialog ref={dialog} className={styles.modal} data-testid="moment-modal" onClose={onClose} onCancel={onClose}
      aria-labelledby="moment-title">
      <header className={styles.modalHead}>
        <h2 id="moment-title">{peak.song ?? "Între piese"} · minutul {minuteOf(peak.t)} ({clock(peak.t)})</h2>
        <button type="button" className="button" onClick={onClose}>Închide</button>
      </header>
      <p className="muted">Reacție {decimal(peak.reaction)} · {peak.n_sources} surse</p>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p className="muted">Se încarcă clipurile…</p>}
      {data && data.clips.length === 0 && <p data-testid="moment-message">{data.message ?? "Niciun clip din acest moment"}</p>}
      {data && data.clips.length > 0 && (
        <ul className={styles.clips}>
          {data.clips.map((c) => (
            <li key={c.media_id} data-testid="moment-clip" data-media-id={c.media_id} data-start-s={c.start_s}>
              {c.url ? (
                <video src={clipSrc(c.url, c.start_s)} controls muted playsInline preload="metadata"
                  onLoadedMetadata={(e) => { e.currentTarget.currentTime = c.start_s; }} />
              ) : <div className={styles.noPreview}>Previzualizare indisponibilă</div>}
              <span className="muted">{c.source === "fan" ? "fan" : c.source === "pro" ? "fotograf" : "echipă"} · pornit de la {clock(c.start_s)} în clip</span>
            </li>
          ))}
        </ul>
      )}
    </dialog>
  );
}
