"use client";
// The promotion post card (23 §9, §14): teaser preview, editable text, platforms, proposed time.
// Approving it approves the teaser in the same step; nothing is posted automatically (01 §6).
import { useState } from "react";
import { useToast } from "@/components/Toast";
import { DecisionBar, STATUS_LABEL, decide } from "./Decision";
import { dateTimeLocal } from "./format";
import styles from "./radar.module.css";
import type { DecisionResult, PostProposal } from "./types";

const PLATFORM_LABEL = { instagram_reels: "Instagram Reels", tiktok: "TikTok" } as const;

export function PostCard({ proposal, canDecide, onDecided }: {
  proposal: PostProposal;
  canDecide: boolean;
  onDecided: () => void;
}) {
  const toast = useToast();
  const shown = proposal.edited_payload ?? proposal.payload;
  const [editing, setEditing] = useState(false);
  const [caption, setCaption] = useState(shown.caption);
  const [download, setDownload] = useState<string | null>(null);
  const open = proposal.status === "proposed" && canDecide;
  const edited = caption !== proposal.payload.caption;
  const downloadUrl = download ?? (proposal.teaser?.status === "approved" ? proposal.teaser.url : null);

  const approve = () =>
    edited ? decide(proposal.id, { decision: "edit", edited_payload: { ...proposal.payload, caption } })
      : decide(proposal.id, { decision: "approve" });

  const done = (result: DecisionResult) => {
    setDownload(result.teaser?.download_url ?? null);
    onDecided();
  };

  const copy = async () => {
    await navigator.clipboard.writeText(`${caption}\n\n${shown.hashtags.join(" ")}`);
    toast("Text copiat", "success");
  };

  return (
    <article className={styles.card} data-testid="post-card">
      <header className={styles.cardHead}>
        <h3>Postare</h3>
        <span className={styles.approvalStatus}>{STATUS_LABEL[proposal.status]}</span>
      </header>
      {proposal.teaser?.url ? (
        <video className={styles.teaser} src={proposal.teaser.url} controls muted playsInline preload="metadata" />
      ) : (
        <p className={styles.noTeaser}>{shown.note ?? "fără teaser"}</p>
      )}
      {editing && open ? (
        <label className={styles.field}>
          Textul ({caption.length}/150)
          <textarea value={caption} maxLength={150} rows={3} onChange={(e) => setCaption(e.target.value)}
            data-testid="post-caption-input" />
        </label>
      ) : (
        <p className={styles.caption} data-testid="post-caption">{caption}</p>
      )}
      <p className={styles.hashtags}>{shown.hashtags.join(" ")}</p>
      <dl className={styles.meta}>
        <dt>Platforme</dt><dd>{shown.platforms.map((p) => PLATFORM_LABEL[p]).join(", ")}</dd>
        <dt>Momentul propus</dt><dd data-testid="post-time">{dateTimeLocal(shown.proposed_at)}</dd>
        <dt>Țintire</dt><dd>{shown.targeting_note}</dd>
      </dl>
      {proposal.comment && <p className="muted">Motiv: {proposal.comment}</p>}
      {open && (
        <DecisionBar approvalId={proposal.id} onApprove={approve} onDecided={done}
          approveLabel={edited ? "Aprobă cu modificări" : "Aprobă"}
          extra={!editing && (
            <button type="button" className={styles.secondaryButton} onClick={() => setEditing(true)}>Editează</button>
          )} />
      )}
      {(proposal.status === "approved" || proposal.status === "edited") && (
        <div className={styles.decision}>
          {downloadUrl && <a className="button" href={downloadUrl} download data-testid="teaser-download">Descarcă teaserul</a>}
          <button type="button" className={styles.secondaryButton} onClick={copy}>Copiază textul</button>
        </div>
      )}
    </article>
  );
}
