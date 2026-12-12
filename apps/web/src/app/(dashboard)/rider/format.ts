// Romanian wording of the Rider Auditor page (21 §5.4, §8), kept apart so the e2e specs can check it.
import type { Counts, Rider } from "./types";

/** „1 problemă gravă”, „2 probleme grave”, „20 de probleme grave” (the „de” from 20 on). */
export function plural(n: number, one: string, many: string): string {
  if (n === 1) return `1 ${one}`;
  const de = n !== 0 && (n % 100 === 0 || n % 100 >= 20) ? "de " : "";
  return `${n} ${de}${many}`;
}

/** „2 probleme grave, 2 de confirmat, 20 în regulă” (21 §8). */
export function summary(c: Counts): string {
  return `${plural(c.red, "problemă gravă", "probleme grave")}, ${c.yellow} de confirmat, ${c.green} în regulă`;
}

export const STATUS_TITLE = { red: "Probleme grave", yellow: "De confirmat", green: "În regulă" } as const;

export const CATEGORY = {
  mic: "Microfoane", di: "DI", monitor: "Monitoare", iem: "In-ear", backline: "Backline", power: "Curent",
  stage: "Scenă", riser: "Praticabile", foh: "FOH", lighting: "Lumini", hospitality: "Hospitality", other: "Altele",
} as Record<string, string>;

export const MAILTO_LIMIT = 1800;
export const TOO_LONG = "Textul e prea lung pentru deschiderea directă";

/** The `mailto:` link, or null when the encoded link is over 1.800 characters (21 §5.4). */
export function mailtoHref(to: string | null, subject: string, body: string): string | null {
  const href = `mailto:${to ? encodeURIComponent(to).replace(/%40/g, "@") : ""}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  return href.length > MAILTO_LIMIT ? null : href;
}

export function longDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

export function metres(x: number): string {
  return `${String(Math.round(x * 10) / 10).replace(".", ",")} m`;
}

/** „24 de cerințe; canalele 1–16, din tabelul de pe pagina 3” (21 §8), or the warning of the extraction check. */
export function extractionLine(r: Rider): string {
  const n = plural(r.items.length, "cerință", "cerințe");
  const x = r.extraction;
  const expected = x?.channels?.expected ?? [];
  if (x?.ok && x.table_page && expected.length) {
    return `${n}; canalele ${expected[0]}–${expected[expected.length - 1]}, din tabelul de pe pagina ${x.table_page}`;
  }
  return `${n}; ${r.message ?? ""}`.trim();
}
