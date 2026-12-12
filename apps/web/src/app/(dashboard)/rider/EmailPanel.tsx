"use client";
// The email to the venue (21 §5.4): editable by the tour manager, never sent by the app. „Copiază” puts it in the
// clipboard, „Deschide în email” opens the user's email client (`mailto:`); what they did is saved as the status.
import { useEffect, useRef, useState } from "react";
import { apiJson } from "@/lib/api";
import { TOO_LONG, mailtoHref } from "./format";
import type { RiderEmail } from "./types";
import styles from "./rider.module.css";

const STATUS_TEXT: Record<RiderEmail["status"], string> = {
  draft: "ciornă", copied: "copiat", opened_mailto: "deschis în email",
};

export function EmailPanel({ email, canEdit }: { email: RiderEmail; canEdit: boolean }) {
  const [body, setBody] = useState(email.body);
  const [status, setStatus] = useState(email.status);
  const [note, setNote] = useState<string | null>(null);
  const saved = useRef(email.body);

  useEffect(() => { setBody(email.body); setStatus(email.status); saved.current = email.body; setNote(null); }, [email]);

  async function patch(change: Partial<Pick<RiderEmail, "body" | "status">>) {
    if (!canEdit) return;
    try {
      const r = await apiJson<RiderEmail>(`/api/rider-emails/${email.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(change),
      });
      saved.current = r.body;
      setStatus(r.status);
    } catch {
      setNote("Nu am putut salva modificarea.");
    }
  }

  const saveBody = () => (body !== saved.current ? patch({ body }) : Promise.resolve());

  async function copy() {
    try {
      await navigator.clipboard.writeText(body);
      setNote("Copiat în clipboard.");
      await saveBody();
      await patch({ status: "copied" });
    } catch {
      setNote("Browserul nu a permis copierea: selectează textul și copiază-l manual.");
    }
  }

  const href = mailtoHref(email.to_email, email.subject, body);

  return (
    <section className={styles.card} data-testid="rider-email">
      <div className={styles.cardHead}>
        <h2>Emailul către sală</h2>
        <span className="muted" data-testid="email-status">{STATUS_TEXT[status]}</span>
      </div>
      <dl className={styles.emailMeta}>
        <dt>Către</dt><dd data-testid="email-to">{email.to_email ?? "– (sala nu are contact de producție)"}</dd>
        <dt>Subiect</dt><dd data-testid="email-subject">{email.subject}</dd>
      </dl>
      <textarea className={styles.emailBody} data-testid="email-body" value={body} readOnly={!canEdit}
        aria-label="Textul emailului" rows={18}
        onChange={(e) => setBody(e.target.value)} onBlur={() => { void saveBody(); }} />
      <div className={styles.emailActions}>
        <button type="button" className="button" data-testid="email-copy" onClick={copy}>Copiază</button>
        {canEdit && href && (
          <a className="button" data-testid="email-mailto" href={href}
            onClick={() => { void saveBody().then(() => patch({ status: "opened_mailto" })); }}>
            Deschide în email
          </a>
        )}
      </div>
      {canEdit && !href && <p className="muted" data-testid="email-too-long">{TOO_LONG}</p>}
      {note && <p className="muted" role="status">{note}</p>}
      <p className="muted">Emailul nu se trimite automat.</p>
    </section>
  );
}
