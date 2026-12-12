"use client";
// Dashboard header (01 §11): navigation, tour selector, role badge, and the slot for the demo role switcher.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { FEATURES } from "@/lib/features";
import { ROLE_LABELS } from "@/lib/session";
import { useSession } from "./SessionProvider";

export function AppHeader() {
  const pathname = usePathname();
  const { status, me, tour, selectTour } = useSession();

  return (
    <header className="app-header" data-testid="app-header">
      <Link href="/" className="brand">
        TourMind
      </Link>
      <nav aria-label="Funcții" className="app-nav">
        {FEATURES.map((f) => (
          <Link key={f.href} href={f.href} aria-current={pathname.startsWith(f.href) ? "page" : undefined}>
            {f.label}
          </Link>
        ))}
      </nav>
      <div className="app-header__session">
        {status === "ready" && me && (
          <>
            {me.tours.length > 0 ? (
              <label className="tour-select">
                <span className="visually-hidden">Turneul</span>
                <select value={tour?.tour_id ?? ""} onChange={(e) => selectTour(e.target.value)} data-testid="tour-select">
                  {me.tours.map((t) => (
                    <option key={t.tour_id} value={t.tour_id}>
                      {t.name} · {t.artist_name}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <span className="muted">Niciun turneu</span>
            )}
            {tour && (
              <span className="role-badge" data-testid="role-badge">
                {ROLE_LABELS[tour.role]}
              </span>
            )}
            {/* the demo role switcher (01 §3, POST /api/demo/switch-role) is mounted here by #17 */}
            {me.demo_mode && <div className="role-switcher-slot" data-testid="role-switcher-slot" />}
            <span className="muted">{me.name}</span>
          </>
        )}
        {status === "anonymous" && <span className="muted">Neautentificat</span>}
        {status === "error" && <span className="muted">API indisponibil</span>}
      </div>
    </header>
  );
}
