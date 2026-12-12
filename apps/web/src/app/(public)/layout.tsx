// Public pages (fan from the QR, fan's personal link, read-only day sheet): phone first, no login, no header.
import type { ReactNode } from "react";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="public">
      <header className="public-header">TourMind</header>
      <main className="public-main">{children}</main>
    </div>
  );
}
