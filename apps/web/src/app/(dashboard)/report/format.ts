// Romanian formatting (00 §11): 0,62 · 1.200 · 15,5% · 27 februarie 2027.
const MONTHS = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
  "octombrie", "noiembrie", "decembrie"];

export const decimal = (value: number, digits = 2) => value.toFixed(digits).replace(".", ",");
export const integer = (value: number) => Math.round(value).toLocaleString("ro-RO").replace(/\s/g, ".");
export const pct = (value: number) => `${decimal(value, 1)}%`;

export function longDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

export const SECTION_RO: Record<string, string> = {
  chorus: "refrenul", verse: "strofa", intro: "introducerea", outro: "finalul", bridge: "puntea", break: "pauza",
  inst: "partea instrumentală", solo: "solo-ul", start: "începutul", end: "finalul",
};

/** „refrenul piesei «Ecou»” or „piesa «Ecou»” when the song has no annotated sections. */
export function momentPhrase(song: string, section: string | null | undefined): string {
  const name = section ? SECTION_RO[section] : undefined;
  return name ? `${name} piesei «${song}»` : `piesa «${song}»`;
}

export const SEVERITY: Record<string, { status: "red" | "yellow" | "grey"; label: string }> = {
  major: { status: "red", label: "majoră" },
  minor: { status: "yellow", label: "minoră" },
  info: { status: "grey", label: "info" },
};

export const CONFIDENCE_RO: Record<string, string> = {
  high: "încredere ridicată", medium: "încredere medie", low: "încredere scăzută", none: "fără surse",
};
