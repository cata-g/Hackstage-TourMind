import Link from "next/link";
import { FEATURES } from "@/lib/features";

export default function Home() {
  return (
    <>
      <div className="page-title">
        <h1>TourMind</h1>
      </div>
      <p className="muted">Fiecare concert îl face pe următorul mai bun.</p>
      <ul className="feature-grid">
        {FEATURES.map((f) => (
          <li key={f.href}>
            <Link href={f.href} className="card">
              {f.label}
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
