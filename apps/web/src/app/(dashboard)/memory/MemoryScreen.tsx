"use client";
// Tour Memory processing panel (10 §14, #25): the tour manager follows the processing and moderates media;
// the artist only sees the media that carry the optional consent (01 §8).
import { useCallback, useEffect, useState } from "react";
import { DataLabel } from "@/components/DemoDataBadge";
import { useSession } from "@/components/SessionProvider";
import { EmptyState, ErrorState } from "@/components/States";
import { apiJson } from "@/lib/api";
import { useEvents } from "@/lib/useEvents";
import { errorText } from "./format";
import { MediaTable, type Filters } from "./MediaTable";
import { ConcertControls } from "./ConcertControls";
import { Coverage, Figures } from "./Panels";
import { SongStarts } from "./SongStarts";
import type { ConcertOption, IngestPanel, MediaItem, MediaList, TourConcerts } from "./types";
import styles from "./memory.module.css";

const READ_ROLES = ["tour_manager", "artist"];
type Notice = { kind: "ok" | "error"; text: string } | null;

function defaultConcert(concerts: ConcertOption[]): string | null {
  // the live concert has real media; otherwise the most recent played one
  return (concerts.find((c) => c.data_label === "real") ?? [...concerts].reverse().find((c) => c.played) ?? concerts[0])?.id ?? null;
}

export function MemoryScreen() {
  const { status, tour, reload: reloadSession } = useSession();
  const [concerts, setConcerts] = useState<ConcertOption[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [panel, setPanel] = useState<IngestPanel | null>(null);
  const [media, setMedia] = useState<MediaList | null>(null);
  const [filters, setFilters] = useState<Filters>({ status: "", source: "", song_id: "" });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [recomputing, setRecomputing] = useState(false);
  const [patching, setPatching] = useState(false);
  const isManager = tour?.role === "tour_manager";

  const loadConcerts = useCallback(async () => {
    if (!tour) return;
    try {
      const data = await apiJson<TourConcerts>(`/api/tours/${tour.tour_id}/radar`);
      setConcerts(data.concerts);
      setSelected((s) => (s && data.concerts.some((c) => c.id === s) ? s : defaultConcert(data.concerts)));
      setError(null);
    } catch (err) {
      setError(errorText(err));
    }
  }, [tour]);

  const loadPanel = useCallback(async () => {
    if (!selected || !isManager) return;
    try {
      setPanel(await apiJson<IngestPanel>(`/api/concerts/${selected}/ingest`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [selected, isManager]);

  const loadMedia = useCallback(async () => {
    if (!selected) return;
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    try {
      setMedia(await apiJson<MediaList>(`/api/concerts/${selected}/media${params.size ? `?${params}` : ""}`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [selected, filters]);

  useEffect(() => { loadConcerts(); }, [loadConcerts]);
  useEffect(() => { setPanel(null); setMedia(null); setNotice(null); }, [selected]);
  useEffect(() => { loadPanel(); }, [loadPanel]);
  useEffect(() => { loadMedia(); }, [loadMedia]);

  const refresh = useCallback(() => { loadPanel(); loadMedia(); }, [loadPanel, loadMedia]);

  // placements and finished jobs arrive as events (10 §13): the figures follow without a manual reload
  useEvents({ concertId: selected ?? undefined }, (event) => {
    if (selected && (event.type === "media" || (event.type === "job" && event.status === "done"))) refresh();
  });

  const toggleHidden = async (item: MediaItem) => {
    setBusyId(item.id);
    try {
      await apiJson(`/api/media/${item.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ hidden: !item.hidden }),
      });
      setMedia((m) => m && { ...m, media: m.media.map((x) => (x.id === item.id ? { ...x, hidden: !item.hidden } : x)) });
      setNotice({ kind: "ok", text: item.hidden ? "Materialul poate intra din nou în montaje." : "Materialul nu mai intră în montaje, dar rămâne în statistica de reacție." });
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setBusyId(null);
    }
  };

  const recompute = async () => {
    if (!selected) return;
    setRecomputing(true);
    try {
      await apiJson(`/api/concerts/${selected}/recompute-reactions`, { method: "POST" });
      setNotice({ kind: "ok", text: "Recalcularea reacției a pornit; rezultatul apare în Show Report." });
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setRecomputing(false);
    }
  };

  const patchConcert = async (change: { uploads_open?: boolean; status?: "done" }) => {
    if (!selected) return;
    setPatching(true);
    try {
      const res = await apiJson<{ uploads_open: boolean; status: IngestPanel["status"] }>(`/api/concerts/${selected}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(change),
      });
      setPanel((p) => p && { ...p, uploads_open: res.uploads_open, status: res.status });
      setNotice({ kind: "ok", text: change.status === "done"
        ? "Concertul e marcat ca încheiat: raportul se poate genera din Show Report."
        : res.uploads_open ? "Încărcarea e deschisă." : "Încărcarea e închisă." });
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setPatching(false);
    }
  };

  const saveStarts = async (songs: { position: number; song_id: string; start_t: number }[]) => {
    if (!selected) return;
    setSaving(true);
    try {
      await apiJson(`/api/concerts/${selected}/performed`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ songs }),
      });
      setNotice({ kind: "ok", text: "Începuturile au fost salvate, iar materialele plasate s-au mutat odată cu ele." });
      refresh();
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  if (status === "loading") return <p className="muted">Se încarcă…</p>;
  if (status === "anonymous") return <EmptyState title="Autentifică-te ca să vezi Tour Memory" />;
  if (status === "error") return <ErrorState message="Nu pot încărca datele turneului." onRetry={reloadSession} />;
  if (!tour) return <EmptyState title="Niciun turneu" />;
  if (!READ_ROLES.includes(tour.role)) return <EmptyState title="Panoul de procesare e pentru tour manager și artist" />;
  if (error && !concerts) return <ErrorState message={error} onRetry={loadConcerts} />;
  if (!concerts) return <p className="muted">Se încarcă…</p>;
  if (concerts.length === 0) return <EmptyState title="Turneul nu are încă concerte" />;

  const current = concerts.find((c) => c.id === selected);
  const demo = panel?.data_label === "demonstrativ";

  return (
    <div className={styles.screen}>
      <div className={styles.toolbar}>
        <label>
          <span className="visually-hidden">Concert</span>
          <select value={selected ?? ""} onChange={(e) => setSelected(e.target.value)} aria-label="Concert">
            {concerts.map((c) => <option key={c.id} value={c.id}>{c.city} · {c.date}</option>)}
          </select>
        </label>
        {current && <DataLabel dataLabel={current.data_label} />}
        {isManager && (
          <button type="button" className="button" onClick={recompute} disabled={recomputing || demo}
            title={demo ? "Reacțiile concertelor demonstrative vin din seed și nu se recalculează" : undefined}>
            {recomputing ? "Se pornește…" : "Recalculează reacția"}
          </button>
        )}
        <button type="button" className="button" onClick={refresh}>Reîncarcă</button>
        {isManager && panel && (
          <ConcertControls status={panel.status} uploadsOpen={panel.uploads_open} busy={patching} demo={demo}
            onPatch={patchConcert} />
        )}
      </div>

      {notice && <p className={styles.notice} data-kind={notice.kind} data-testid="notice" role={notice.kind === "error" ? "alert" : "status"}>{notice.text}</p>}
      {error && <ErrorState message={error} onRetry={() => { setError(null); refresh(); }} />}

      {isManager && (panel ? <><Figures panel={panel} /><Coverage panel={panel} /></> : !error && <p className="muted">Se încarcă cifrele…</p>)}
      {media ? (
        <MediaTable media={media.media} songs={panel?.coverage ?? []} filters={filters} onFilters={setFilters}
          canHide={isManager} onToggleHidden={toggleHidden} busyId={busyId} />
      ) : !error && <p className="muted">Se încarcă materialele…</p>}
      {isManager && panel && <SongStarts songs={panel.coverage} saving={saving} onSave={saveStarts} />}
    </div>
  );
}
