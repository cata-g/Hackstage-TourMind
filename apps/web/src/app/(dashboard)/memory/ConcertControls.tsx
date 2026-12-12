"use client";
// Concert settings for the tour manager (10 §13-§14): open or close uploads, and mark the concert as over, which
// stops nothing else but lets Show Report be generated (20 §11). `PATCH /api/concerts/{id}` (#19).
import styles from "./memory.module.css";

export function ConcertControls({ status, uploadsOpen, busy, demo, onPatch }: {
  status: "planned" | "today" | "done";
  uploadsOpen: boolean;
  busy: boolean;
  demo: boolean;
  onPatch: (change: { uploads_open?: boolean; status?: "done" }) => void;
}) {
  const over = status === "done";
  const end = () => {
    if (window.confirm("Marchezi concertul ca încheiat? După asta se poate genera Show Report.")) onPatch({ status: "done" });
  };
  return (
    <div className={styles.controls} data-testid="concert-controls">
      <label className={styles.switch}>
        <input type="checkbox" checked={uploadsOpen} disabled={busy || demo} data-testid="uploads-open"
          onChange={(e) => onPatch({ uploads_open: e.target.checked })} />
        Încărcare deschisă
      </label>
      {over ? (
        <span className="muted" data-testid="concert-over">Concert încheiat</span>
      ) : (
        <button type="button" className="button" onClick={end} disabled={busy || demo} data-testid="end-concert">
          Concertul s-a încheiat
        </button>
      )}
    </div>
  );
}
