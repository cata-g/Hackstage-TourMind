"use client";
// The tour map (23 §4): Romania as a static SVG, the route in date order, played concerts as neutral dots with
// the evening's reaction and moment, upcoming ones coloured by sales pace, with the break-even badge for the
// tour manager (the API only sends `break_even_alert` to the tour manager).
import { cityName, decimal } from "./format";
import { ROMANIA_OUTLINE, mapHeight, project } from "./romania";
import styles from "./radar.module.css";
import type { ConcertItem } from "./types";

const WIDTH = 640;

export function pointLabel(c: ConcertItem): string {
  const city = cityName(c.city);
  if (c.played) {
    return c.reaction ? `${city} · ${decimal(c.reaction.mean)} · «${c.reaction.moment.title}»` : `${city} · jucat`;
  }
  return city;
}

export function RomaniaMap({ concerts, selectedId, onSelect }: {
  concerts: ConcertItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const height = mapHeight(WIDTH);
  const outline = ROMANIA_OUTLINE.map(([lon, lat]) => project(lon, lat, WIDTH).map((v) => v.toFixed(1)).join(",")).join(" ");
  const placed = concerts.filter((c) => c.lat != null && c.lon != null); // already in date order (API)
  const points = placed.map((c) => ({ c, xy: project(c.lon!, c.lat!, WIDTH) }));

  return (
    <figure className={styles.map}>
      <svg viewBox={`-10 -10 ${WIDTH + 20} ${height + 20}`} role="img" aria-label="Harta turneului" data-testid="tour-map">
        <polygon points={outline} className={styles.country} />
        <polyline
          points={points.map(({ xy }) => xy.map((v) => v.toFixed(1)).join(",")).join(" ")}
          className={styles.route}
          data-testid="map-route"
          data-order={placed.map((c) => c.code).join(",")}
        />
        {points.map(({ c, xy: [x, y] }, i) => {
          const status = c.played ? "played" : c.radar_status;
          const alert = c.break_even_alert;
          return (
            <g
              key={c.id}
              className={styles.point}
              data-testid={`map-point-${c.code}`}
              data-status={status}
              aria-current={c.id === selectedId ? "true" : undefined}
              role="button"
              tabIndex={0}
              aria-label={`${pointLabel(c)}${alert ? ", sub pragul de break-even" : ""}`}
              onClick={() => onSelect(c.id)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(c.id)}
            >
              <circle cx={x} cy={y} r={22} className={styles.hit} />
              <circle cx={x} cy={y} r={c.id === selectedId ? 11 : 9} className={styles[`dot_${status}`]} />
              <text x={x} y={y + (i % 2 ? 30 : -16)} textAnchor="middle" className={styles.pointLabel}
                data-testid={`map-label-${c.code}`}>
                {pointLabel(c)}
              </text>
              {alert && (
                <g data-testid={`break-even-badge-${c.code}`} aria-hidden="true">
                  <circle cx={x + 11} cy={y - 11} r={8} className={styles.badge} />
                  <text x={x + 11} y={y - 7.5} textAnchor="middle" className={styles.badgeText}>!</text>
                </g>
              )}
            </g>
          );
        })}
      </svg>
      <figcaption className={styles.legend}>
        <span><i className={styles.dot_played} /> jucat</span>
        <span><i className={styles.dot_green} /> în ritm</span>
        <span><i className={styles.dot_yellow} /> puțin sub ritm</span>
        <span><i className={styles.dot_red} /> sub ritm</span>
        <span><i className={styles.dot_no_data} /> fără date</span>
      </figcaption>
    </figure>
  );
}
