"use client";
// The setlist card (23 §8, §14): the proposed order with the moved songs highlighted and their reasons, the data
// basis, and drag & drop to edit it. When the tour manager edits, the 6 rules are warnings only (TC-TR-17).
import { useMemo, useState } from "react";
import { DecisionBar, STATUS_LABEL, decide } from "./Decision";
import { decimal } from "./format";
import { changesFor, checkRules } from "./rules";
import styles from "./radar.module.css";
import type { PlannedSong, SetlistProposal } from "./types";

export function SetlistCard({ proposal, planned, canDecide, onDecided }: {
  proposal: SetlistProposal;
  planned: PlannedSong[];
  canDecide: boolean;
  onDecided: () => void;
}) {
  const payload = proposal.edited_payload ?? proposal.payload;
  const [order, setOrder] = useState<string[]>(payload.setlist);
  const [editing, setEditing] = useState(false);
  const [dragFrom, setDragFrom] = useState<number | null>(null);
  const open = proposal.status === "proposed" && canDecide;

  // the songs as they were when the proposal was made (previous_setlist), with their tempo and score
  const info = useMemo(() => new Map(planned.map((s) => [s.ref, s])), [planned]);
  const previousSongs = useMemo(
    () => proposal.payload.previous_setlist.map((ref, i) => ({ ...(info.get(ref) as PlannedSong), ref, position: i + 1 })),
    [proposal.payload.previous_setlist, info],
  );
  const reasons = useMemo(
    () => new Map(proposal.payload.changes.map((c) => [`${c.song}:${c.from}:${c.to}`, c.reason])),
    [proposal.payload.changes],
  );
  const changes = changesFor(proposal.payload.previous_setlist, order, reasons, "Mutată de tour manager.");
  const byRef = new Map(changes.map((c) => [c.song, c]));
  const edited = order.join() !== proposal.payload.setlist.join();
  const warnings = editing || edited ? checkRules(previousSongs, order) : [];

  const move = (from: number, to: number) => {
    if (to < 0 || to >= order.length || from === to) return;
    const next = [...order];
    const [song] = next.splice(from, 1);
    next.splice(to, 0, song);
    setOrder(next);
  };

  const approve = () =>
    edited ? decide(proposal.id, { decision: "edit", edited_payload: { ...proposal.payload, setlist: order, changes } })
      : decide(proposal.id, { decision: "approve" });

  return (
    <article className={styles.card} data-testid="setlist-card">
      <header className={styles.cardHead}>
        <h3>Setlist</h3>
        <span className={styles.approvalStatus}>{STATUS_LABEL[proposal.status]}</span>
      </header>
      <p className="muted" data-testid="setlist-basis">Pe baza a {payload.data_basis}</p>
      <ol className={styles.setlist} data-testid="setlist-order">
        {order.map((ref, i) => {
          const song = info.get(ref);
          const change = byRef.get(ref);
          return (
            <li
              key={ref}
              data-testid={`setlist-song-${ref}`}
              className={`${styles.song} ${change ? styles.moved : ""} ${dragFrom === i ? styles.dragging : ""}`}
              draggable={editing && open}
              onDragStart={(e) => { setDragFrom(i); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", ref); }}
              onDragOver={(e) => { if (dragFrom != null) e.preventDefault(); }}
              onDrop={(e) => { e.preventDefault(); if (dragFrom != null) move(dragFrom, i); setDragFrom(null); }}
              onDragEnd={() => setDragFrom(null)}
            >
              <span className={styles.songPos}>{i + 1}</span>
              <span className={styles.songTitle}>
                {song?.title ?? ref}
                {song?.tempo === "slow" && <span className={styles.tag}>lentă</span>}
                {song?.is_encore && <span className={styles.tag}>bis</span>}
              </span>
              <span className={styles.songScore}>{song?.score == null ? "fără date" : decimal(song.score)}</span>
              {editing && open && (
                <span className={styles.moveButtons}>
                  <button type="button" aria-label={`Mută ${song?.title} mai sus`} onClick={() => move(i, i - 1)}>↑</button>
                  <button type="button" aria-label={`Mută ${song?.title} mai jos`} onClick={() => move(i, i + 1)}>↓</button>
                </span>
              )}
              {change && <p className={styles.reason}>de pe {change.from} pe {change.to}: {change.reason}</p>}
            </li>
          );
        })}
      </ol>
      {warnings.length > 0 && (
        <ul className={styles.warnings} data-testid="rule-warnings">
          {warnings.map((w) => (
            <li key={w.rule} data-rule={w.rule}>Regula {w.rule}: {w.message}</li>
          ))}
          <li className="muted">Avertismentele nu blochează aprobarea: decizia e a ta.</li>
        </ul>
      )}
      {proposal.comment && <p className="muted">Motiv: {proposal.comment}</p>}
      {open && (
        <DecisionBar approvalId={proposal.id} onApprove={approve} onDecided={() => onDecided()}
          approveLabel={edited ? "Aprobă cu modificări" : "Aprobă"}
          extra={!editing && (
            <button type="button" className={styles.secondaryButton} onClick={() => setEditing(true)}>Editează</button>
          )} />
      )}
    </article>
  );
}
