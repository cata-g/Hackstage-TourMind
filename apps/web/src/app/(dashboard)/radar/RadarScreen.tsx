"use client";
// Tour Radar (23 §14): the map on the left, the list on the right, the city panel below. Data from #43–#45.
import { useCallback, useEffect, useState } from "react";
import { useSession } from "@/components/SessionProvider";
import { EmptyState, ErrorState } from "@/components/States";
import { apiJson } from "@/lib/api";
import { useEvents } from "@/lib/useEvents";
import { CityPanel } from "./CityPanel";
import { ConcertList } from "./ConcertList";
import { errorText } from "./Decision";
import { RomaniaMap } from "./RomaniaMap";
import styles from "./radar.module.css";
import type { ConcertRadar, TourRadar } from "./types";

const READ_ROLES = ["tour_manager", "artist", "label"];

function defaultConcert(radar: TourRadar): string | null {
  const upcoming = radar.concerts.filter((c) => !c.played);
  return (upcoming.find((c) => c.radar_status === "red") ?? upcoming[0] ?? radar.concerts[0])?.id ?? null;
}

export function RadarScreen() {
  const { status, tour, reload: reloadSession } = useSession();
  const [radar, setRadar] = useState<TourRadar | null>(null);
  const [panel, setPanel] = useState<ConcertRadar | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadTour = useCallback(async () => {
    if (!tour) return;
    try {
      const data = await apiJson<TourRadar>(`/api/tours/${tour.tour_id}/radar`);
      setRadar(data);
      setSelected((s) => (s && data.concerts.some((c) => c.id === s) ? s : defaultConcert(data)));
      setError(null);
    } catch (err) {
      setError(errorText(err));
    }
  }, [tour]);

  const loadPanel = useCallback(async () => {
    if (!selected) return;
    try {
      setPanel(await apiJson<ConcertRadar>(`/api/concerts/${selected}/radar`));
    } catch (err) {
      setError(errorText(err));
    }
  }, [selected]);

  useEffect(() => { loadTour(); }, [loadTour]);
  useEffect(() => { loadPanel(); }, [loadPanel]);

  // proposals, decisions and recomputes arrive as events: refresh what is on screen
  useEvents({ concertId: selected ?? undefined }, (event) => {
    if (event.type === "proposals" || event.type === "approval" || (event.type === "job" && event.status === "done")) {
      loadTour();
      loadPanel();
    }
  });

  const refresh = () => { loadTour(); loadPanel(); };

  if (status === "loading") return <p className="muted">Se încarcă…</p>;
  if (status === "anonymous") return <EmptyState title="Autentifică-te ca să vezi turneul" />;
  if (status === "error") return <ErrorState message="Nu pot încărca datele turneului." onRetry={reloadSession} />;
  if (!tour) return <EmptyState title="Niciun turneu" />;
  if (!READ_ROLES.includes(tour.role)) {
    return <EmptyState title="Tour Radar e pentru tour manager, artist și label" />;
  }
  if (error && !radar) return <ErrorState message={error} onRetry={refresh} />;
  if (!radar) return <p className="muted">Se încarcă…</p>;

  return (
    <div className={styles.screen}>
      <div className={styles.top}>
        <RomaniaMap concerts={radar.concerts} selectedId={selected} onSelect={setSelected} />
        <ConcertList concerts={radar.concerts} selectedId={selected} onSelect={setSelected} />
      </div>
      {panel && panel.concert.id === selected && (
        <CityPanel data={panel} isTourManager={tour.role === "tour_manager"} onChanged={refresh} />
      )}
    </div>
  );
}
