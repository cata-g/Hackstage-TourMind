import { ApiError } from "@/lib/api";

/** 125.4 -> "2:05" (minutes:seconds on the concert axis). */
export function mmss(seconds: number | null | undefined): string {
  if (seconds == null) return "–";
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function num(value: number | null | undefined): string {
  return value == null ? "–" : value.toLocaleString("ro-RO");
}

export function pct(value: number | null | undefined): string {
  return value == null ? "–" : `${value.toLocaleString("ro-RO", { maximumFractionDigits: 1 })}%`;
}

/** What the API said, or a plain sentence: the page never shows a raw stack or an empty error. */
export function errorText(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 403) return "Rolul tău nu are acces la această acțiune.";
    if (err.status === 401) return "Sesiunea a expirat. Autentifică-te din nou.";
    if (typeof err.detail === "string") return err.detail;
    return `Eroare ${err.status}`;
  }
  return err instanceof Error ? err.message : "Eroare necunoscută";
}
