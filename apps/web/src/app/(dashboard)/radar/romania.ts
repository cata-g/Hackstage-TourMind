// Simplified outline of Romania as [lon, lat] (P0: static SVG, no tiles, works offline, 23 §4).
// About 50 points: enough to recognise the country, not for navigation.
export const ROMANIA_OUTLINE: [number, number][] = [
  [20.26, 46.12], [20.76, 46.27], [21.18, 46.4], [21.44, 46.69], [21.66, 47.0], [22.01, 47.38], [22.32, 47.75],
  [22.88, 47.95], [23.49, 47.97], [24.03, 47.95], [24.6, 47.95], [24.92, 47.73], [25.53, 47.89], [26.2, 48.0],
  [26.62, 48.26], [27.24, 47.83], [27.55, 47.47], [28.07, 47.0], [28.24, 46.62], [28.1, 46.1], [28.2, 45.47],
  [28.71, 45.22], [29.42, 45.44], [29.66, 45.21], [29.62, 44.84], [29.0, 44.75], [28.79, 44.47], [28.65, 44.18],
  [28.58, 43.74], [28.03, 43.81], [27.67, 43.98], [27.27, 44.13], [26.6, 43.98], [26.11, 43.68], [25.39, 43.62],
  [24.65, 43.7], [24.11, 43.74], [23.48, 43.85], [22.88, 43.84], [22.53, 44.04], [22.67, 44.29], [22.46, 44.6],
  [22.15, 44.48], [21.62, 44.65], [21.37, 44.86], [21.48, 45.18], [21.0, 45.33], [20.8, 45.75], [20.26, 46.12],
];

export const BOUNDS = { minLon: 20.0, maxLon: 30.0, minLat: 43.4, maxLat: 48.5 };

/** Equirectangular projection scaled by cos(latitude) at the centre of Romania: good enough at this size. */
export function project(lon: number, lat: number, width: number): [number, number] {
  const k = Math.cos((46 * Math.PI) / 180);
  const w = (BOUNDS.maxLon - BOUNDS.minLon) * k;
  const scale = width / w;
  return [(lon - BOUNDS.minLon) * k * scale, (BOUNDS.maxLat - lat) * scale];
}

export function mapHeight(width: number): number {
  return project(BOUNDS.minLon, BOUNDS.minLat, width)[1];
}
