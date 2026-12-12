"use client";
// The list next to the map (23 §14): city, date, status, share sold, alert.
import { DataLabel } from "@/components/DemoDataBadge";
import { StatusPill, type Status } from "@/components/StatusPill";
import { cityName, dayMonth, percent } from "./format";
import styles from "./radar.module.css";
import type { ConcertItem } from "./types";

const PACE_LABEL = { green: "în ritm", yellow: "puțin sub ritm", red: "sub ritm" } as const;

export function statusPill(c: ConcertItem): { status: Status; label: string } {
  if (c.played) return { status: "grey", label: "jucat" };
  if (c.radar_status === "no_data") return { status: "grey", label: c.radar_label ?? "fără date de vânzare" };
  const pace = c.radar_status as "green" | "yellow" | "red";
  const label = c.pace?.sold_out ? "sold out" : PACE_LABEL[pace];
  return { status: pace, label };
}

export function ConcertList({ concerts, selectedId, onSelect }: {
  concerts: ConcertItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <table className={styles.table} data-testid="concert-list">
      <thead>
        <tr><th>Oraș</th><th>Data</th><th>Status</th><th>Vândut</th><th>Alertă</th></tr>
      </thead>
      <tbody>
        {concerts.map((c) => {
          const pill = statusPill(c);
          return (
            <tr key={c.id} aria-selected={c.id === selectedId} className={styles.row} data-testid={`concert-row-${c.code}`}>
              <td>
                <button type="button" className={styles.linkButton} onClick={() => onSelect(c.id)}>{cityName(c.city)}</button>
                {" "}<DataLabel dataLabel={c.data_label} />
              </td>
              <td>{dayMonth(c.date)}</td>
              <td><StatusPill status={pill.status} label={pill.label} /></td>
              <td>{c.pace ? percent(c.pace.sold_pct) : "–"}</td>
              <td>
                {c.break_even_alert ? (
                  <span className={styles[`alert_${c.break_even_alert.level}`]}>
                    {c.break_even_alert.level === "red" ? "risc de pierdere" : "aproape de prag"}
                  </span>
                ) : c.cost_missing_message ? <span className="muted">fără cost</span> : "–"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
