"use client";
// Rider Auditor (21 §8): the tour rider (upload, what was extracted, by category with the source page), then the
// audit for a concert: summary on top; stage plot, checks grouped red → yellow → green, and the email to the venue.
// Tour manager, artist and crew see the same page; only the tour manager uploads, starts audits and edits the email.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSession } from "@/components/SessionProvider";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusPill } from "@/components/StatusPill";
import { ApiError, apiJson } from "@/lib/api";
import { EmailPanel } from "./EmailPanel";
import { CATEGORY, STATUS_TITLE, extractionLine, longDate, summary } from "./format";
import { StagePlot } from "./StagePlot";
import type { Audit, AuditSummary, Check, CheckStatus, ConcertOption, PlotElement, Rider, RiderVersion } from "./types";
import styles from "./rider.module.css";

const READ_ROLES = ["tour_manager", "artist", "crew"];
const POLL_MS = 1500;
const POLL_LIMIT_MS = 120_000;

const errorText = (err: unknown, fallback: string) =>
  err instanceof ApiError && typeof err.detail === "string" ? err.detail : fallback;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function RiderSection({ tourId, canEdit, rider, onUploaded }: {
  tourId: string; canEdit: boolean; rider: Rider | null; onUploaded: (riderId: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setBusy(true); setError(null);
    try {
      const r = await apiJson<{ rider_id: string }>(`/api/tours/${tourId}/riders?filename=${encodeURIComponent(file.name)}`, {
        method: "POST", headers: { "Content-Type": "application/pdf" }, body: file,
      });
      onUploaded(r.rider_id);
    } catch (err) {
      setError(errorText(err, "Nu am putut încărca rider-ul."));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  const groups = useMemo(() => {
    const by = new Map<string, Rider["items"]>();
    for (const it of rider?.items ?? []) by.set(it.category, [...(by.get(it.category) ?? []), it]);
    return [...by.entries()];
  }, [rider]);

  return (
    <section className={styles.card} data-testid="rider-section">
      <div className={styles.cardHead}>
        <div>
          <h2>Rider-ul turneului</h2>
          {rider && <p className="muted">{rider.document.title} · versiunea {rider.version}
            {rider.document.url && <> · <a href={rider.document.url} target="_blank" rel="noreferrer">deschide PDF-ul</a></>}</p>}
        </div>
        {canEdit && (
          <label className="button">
            {busy ? "Se încarcă…" : rider ? "Încarcă o versiune nouă" : "Încarcă rider-ul (PDF)"}
            <input ref={input} type="file" accept="application/pdf,.pdf" hidden disabled={busy} data-testid="rider-upload"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); }} />
          </label>
        )}
      </div>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      {!rider && <p className="muted">{canEdit ? "Încarcă rider-ul tehnic al trupei, în PDF." : "Tour managerul nu a încărcat încă rider-ul."}</p>}
      {rider?.status === "pending" && <p className="muted" data-testid="rider-pending">Extrag cerințele din PDF…</p>}
      {rider?.status === "failed" && <p role="alert" className={styles.error} data-testid="rider-error">{rider.message}</p>}
      {rider?.status === "done" && (
        <>
          <p className={rider.extraction?.ok === false ? styles.warning : styles.extraction} data-testid="rider-summary">
            {extractionLine(rider)}
            {rider.extraction?.source === "rules" && <span className="muted"> · extragere pe reguli, fără LLM</span>}
          </p>
          <details className={styles.items}>
            <summary>Cerințele, pe categorii</summary>
            {groups.map(([cat, items]) => (
              <div key={cat} className={styles.itemGroup}>
                <h3>{CATEGORY[cat] ?? cat}{!items[0].checked && <span className="muted"> · nu se verifică</span>}</h3>
                <ul>
                  {items.map((it) => (
                    <li key={it.id}>
                      <span>{it.qty} × {it.item}{it.channel ? ` (canalele ${it.channel})` : ""}{it.brought_by_band ? " · adus de trupă" : ""}</span>
                      {it.source_page && <span className="muted">pagina {it.source_page}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </details>
        </>
      )}
    </section>
  );
}

function ChecksList({ checks, highlight }: { checks: Check[]; highlight: Set<string> }) {
  return (
    <section className={styles.card} data-testid="rider-checks">
      <h2>Verificările</h2>
      {(["red", "yellow", "green"] as CheckStatus[]).map((s) => {
        const group = checks.filter((c) => c.status === s);
        if (!group.length) return null;
        return (
          <details key={s} open={s !== "green" || highlight.size > 0} className={styles.checkGroup} data-testid={`checks-${s}`}>
            <summary><StatusPill status={s} label={STATUS_TITLE[s]} /> <span className="muted">{group.length}</span></summary>
            <ul>
              {group.map((c) => (
                <li key={c.id} data-testid="check-row" data-status={c.status} data-check-id={c.id}
                  className={highlight.has(c.id) ? styles.highlight : undefined}>
                  <div className={styles.checkLine}>
                    <strong>{c.qty != null ? `${c.qty} × ` : ""}{c.label}</strong>
                    {c.source_page && <span className="muted">pagina {c.source_page}</span>}
                  </div>
                  <div className="muted">{c.reason}{c.venue_value && !c.reason.includes(c.venue_value) ? ` · în sală: ${c.venue_value}` : ""}</div>
                </li>
              ))}
            </ul>
          </details>
        );
      })}
    </section>
  );
}

export function RiderScreen() {
  const { status: sessionStatus, tour } = useSession();
  const role = tour?.role;
  const canEdit = role === "tour_manager";
  const [rider, setRider] = useState<Rider | null | undefined>(undefined);
  const [concerts, setConcerts] = useState<ConcertOption[] | null>(null);
  const [concert, setConcert] = useState<string | null>(null);
  const [audit, setAudit] = useState<Audit | null>(null);
  const [auditing, setAuditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<PlotElement | null>(null);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  const loadRider = useCallback(async (riderId?: string) => {
    if (!tour) return;
    try {
      let id = riderId;
      if (!id) {
        const list = await apiJson<{ riders: RiderVersion[] }>(`/api/tours/${tour.tour_id}/riders`);
        id = list.riders[0]?.id;
      }
      if (!id) { setRider(null); return; }
      // extraction runs in the worker: poll until it is done
      for (const t0 = Date.now(); alive.current && Date.now() - t0 < POLL_LIMIT_MS;) {
        const r = await apiJson<Rider>(`/api/riders/${id}`);
        setRider(r);
        if (r.status !== "pending") return;
        await sleep(POLL_MS);
      }
    } catch (err) {
      setError(errorText(err, "Nu pot încărca rider-ul."));
    }
  }, [tour]);

  const loadConcerts = useCallback(async () => {
    if (!tour) return;
    try {
      const d = await apiJson<{ concerts: ConcertOption[] }>(`/api/tours/${tour.tour_id}/radar`);
      setConcerts(d.concerts);
      setConcert((c) => c ?? d.concerts[0]?.id ?? null);
    } catch (err) {
      setError(errorText(err, "Nu pot încărca concertele."));
    }
  }, [tour]);

  const loadAudit = useCallback(async (concertId: string, newerThan?: string) => {
    for (const t0 = Date.now(); alive.current && Date.now() - t0 < POLL_LIMIT_MS;) {
      const list = await apiJson<{ audits: AuditSummary[] }>(`/api/concerts/${concertId}/rider-audits`);
      const latest = list.audits[0];
      if (!newerThan || (latest && latest.id !== newerThan)) {
        setAudit(latest ? await apiJson<Audit>(`/api/rider-audits/${latest.id}`) : null);
        return;
      }
      await sleep(POLL_MS);
    }
    throw new Error("Verificarea durează prea mult. Reîncarcă pagina peste câteva momente.");
  }, []);

  useEffect(() => {
    if (!tour || !role || !READ_ROLES.includes(role)) return;
    void loadRider();
    void loadConcerts();
  }, [tour, role, loadRider, loadConcerts]);

  useEffect(() => {
    setAudit(null); setSelected(null);
    if (concert) loadAudit(concert).catch((err) => setError(errorText(err, "Nu pot încărca verificarea.")));
  }, [concert, loadAudit]);

  async function startAudit() {
    if (!concert) return;
    setAuditing(true); setError(null); setSelected(null);
    try {
      const before = audit?.id;
      await apiJson(`/api/concerts/${concert}/rider-audits`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      await loadAudit(concert, before ?? "none");
    } catch (err) {
      setError(errorText(err, err instanceof Error ? err.message : "Verificarea nu a pornit."));
    } finally {
      setAuditing(false);
    }
  }

  const highlight = useMemo(() => new Set(selected?.check_ids ?? []), [selected]);
  const selectedChecks = audit?.checks.filter((c) => highlight.has(c.id)) ?? [];

  if (sessionStatus === "loading") return <p className="muted">Se încarcă…</p>;
  if (!tour) return <EmptyState title="Niciun turneu" />;
  if (!role || !READ_ROLES.includes(role)) return <EmptyState title="Rider Auditor e pentru tour manager, artist și echipă" />;
  if (rider === undefined || !concerts) return error ? <ErrorState message={error} onRetry={() => { setError(null); void loadRider(); void loadConcerts(); }} /> : <p className="muted">Se încarcă…</p>;

  const current = concerts.find((c) => c.id === concert);
  return (
    <div className={styles.screen}>
      <RiderSection tourId={tour.tour_id} canEdit={canEdit} rider={rider} onUploaded={(id) => { void loadRider(id); }} />

      <section className={styles.toolbar}>
        <label>
          Concertul{" "}
          <select data-testid="concert-select" value={concert ?? ""} onChange={(e) => setConcert(e.target.value)}>
            {concerts.map((c) => <option key={c.id} value={c.id}>{c.city} · {longDate(c.date)}</option>)}
          </select>
        </label>
        {canEdit && (
          <button type="button" className="button" data-testid="audit-start" onClick={startAudit}
            disabled={auditing || rider?.status !== "done"}>
            {auditing ? "Verific…" : "Verifică"}
          </button>
        )}
        {canEdit && rider?.status !== "done" && <span className="muted">Verificarea pornește după ce rider-ul e extras.</span>}
      </section>

      {error && <p role="alert" className={styles.error} data-testid="rider-page-error">{error}</p>}

      {!audit && !auditing && current && (
        <EmptyState title={`Nicio verificare pentru ${current.city}`}>
          {canEdit ? "Apasă „Verifică” ca să compari rider-ul cu fișa sălii." : "O pornește tour managerul."}
        </EmptyState>
      )}
      {audit?.status === "failed" && <ErrorState message={`Verificarea a eșuat: ${audit.error ?? "eroare necunoscută"}`} />}
      {audit?.status === "done" && (
        <>
          <div className={styles.summaryRow}>
            <p className={styles.summary} data-testid="audit-summary">{summary(audit.counts)}</p>
            <p className="muted">{audit.venue.name}, {audit.venue.city} · rider versiunea {audit.rider.version}</p>
          </div>
          <div className={styles.columns}>
            <div className={styles.column}>
              {audit.stage_plot && <StagePlot plot={audit.stage_plot} selected={selected?.id ?? null}
                onSelect={(e) => setSelected((s) => (s?.id === e.id ? null : e))} />}
              {selected && (
                <section className={styles.card} data-testid="plot-selection">
                  <div className={styles.cardHead}>
                    <h3>{selected.label}</h3>
                    <button type="button" className={styles.linkButton} onClick={() => setSelected(null)}>închide</button>
                  </div>
                  {selectedChecks.length === 0 && <p className="muted">Fără verificări legate de acest element.</p>}
                  <ul className={styles.selectionList}>
                    {selectedChecks.map((c) => (
                      <li key={c.id}><StatusPill status={c.status} /> <strong>{c.qty != null ? `${c.qty} × ` : ""}{c.label}</strong>: {c.reason}</li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
            <div className={styles.column}><ChecksList checks={audit.checks} highlight={highlight} /></div>
            <div className={styles.column}>
              {audit.email ? <EmailPanel email={audit.email} canEdit={audit.can_edit} />
                : <section className={styles.card}><h2>Emailul către sală</h2><p className="muted">Emailul nu e gata încă.</p></section>}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
