// The energy curve's geometry (20 §4.2), pure so it can be tested without a browser (T20 TC-SR-06).
// No path aliases here: the Playwright specs import this file directly.

export type Confidence = "high" | "medium" | "low" | "none";

export interface TimelinePoint {
  t: number;
  song_id: string | null;
  reaction: number | null;
  n_sources: number;
  confidence: Confidence;
}

export const WINDOW_S = 10;

/** Half-width of the confidence band around the curve, in reaction units: wider where confidence is lower. */
export const BAND_HALF_WIDTH: Record<Exclude<Confidence, "none">, number> = { high: 0.03, medium: 0.07, low: 0.12 };

export function bandHalfWidth(confidence: Confidence): number | null {
  return confidence === "none" ? null : BAND_HALF_WIDTH[confidence];
}

/** The curve split at the windows without sources: a gap is a break in the line, never a zero. */
export function segments(points: TimelinePoint[]): TimelinePoint[][] {
  const out: TimelinePoint[][] = [];
  let current: TimelinePoint[] = [];
  for (const p of points) {
    if (p.reaction == null) {
      if (current.length) out.push(current);
      current = [];
    } else {
      current.push(p);
    }
  }
  if (current.length) out.push(current);
  return out;
}

/** Mean band half-width over the windows of one span (a song), for comparing songs. */
export function meanBandHalfWidth(points: TimelinePoint[], start: number, end: number): number | null {
  const widths = points.filter((p) => p.t >= start && p.t < end).map((p) => bandHalfWidth(p.confidence))
    .filter((w): w is number => w != null);
  return widths.length ? widths.reduce((a, b) => a + b, 0) / widths.length : null;
}

export const minuteOf = (t: number) => Math.floor(t / 60);

/** "45:10": minutes and seconds from the start of the concert. */
export function clock(t: number): string {
  const s = Math.max(0, Math.round(t));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
