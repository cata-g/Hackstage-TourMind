"use client";
// The logged-in user (`GET /api/me`) and the tour chosen in the header, shared by every dashboard page.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, apiJson } from "@/lib/api";
import type { Me, TourMembership } from "@/lib/session";

const TOUR_KEY = "tourmind.tour_id";

type Status = "loading" | "ready" | "anonymous" | "error";

interface SessionValue {
  status: Status;
  me: Me | null;
  tour: TourMembership | null;
  selectTour: (tourId: string) => void;
  reload: () => void;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [tourId, setTourId] = useState<string | null>(null);

  const reload = useCallback(() => {
    setStatus("loading");
    apiJson<Me>("/api/me")
      .then((data) => {
        setMe(data);
        const saved = window.localStorage.getItem(TOUR_KEY);
        const ids = data.tours.map((t) => t.tour_id);
        setTourId(saved && ids.includes(saved) ? saved : (ids[0] ?? null));
        setStatus("ready");
      })
      .catch((err) => {
        setMe(null);
        setStatus(err instanceof ApiError && err.status === 401 ? "anonymous" : "error");
      });
  }, []);

  useEffect(reload, [reload]);

  const selectTour = useCallback((id: string) => {
    window.localStorage.setItem(TOUR_KEY, id);
    setTourId(id);
  }, []);

  const value = useMemo<SessionValue>(
    () => ({ status, me, tour: me?.tours.find((t) => t.tour_id === tourId) ?? null, selectTour, reload }),
    [status, me, tourId, selectTour, reload],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession outside SessionProvider");
  return value;
}
