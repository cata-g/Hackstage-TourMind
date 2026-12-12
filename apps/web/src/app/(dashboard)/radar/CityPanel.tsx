"use client";
// The city panel (23 §14): sales vs expected, the cumulative chart, the break-even alert with the first strategy,
// the cost field when the cost is missing, and the two proposals. Costs and decisions: tour manager only.
import { useState } from "react";
import { DataLabel } from "@/components/DemoDataBadge";
import { StatusPill } from "@/components/StatusPill";
import { useToast } from "@/components/Toast";
import { apiJson } from "@/lib/api";
import { statusPill } from "./ConcertList";
import { errorText } from "./Decision";
import { cityName, dayMonth, decimal, integer, percent } from "./format";
import { PostCard } from "./PostCard";
import { SalesChart } from "./SalesChart";
import { SetlistCard } from "./SetlistCard";
import styles from "./radar.module.css";
import type { ConcertRadar } from "./types";

export function CityPanel({ data, isTourManager, onChanged }: {
  data: ConcertRadar;
  isTourManager: boolean;
  onChanged: () => void;
}) {
  const toast = useToast();
  const c = data.concert;
  const [cost, setCost] = useState("");
  const [busy, setBusy] = useState(false);
  const pill = statusPill(c);
  const post = data.proposals.find((p) => p.kind === "post");
  const setlist = data.proposals.find((p) => p.kind === "setlist");

  const saveCost = async () => {
    setBusy(true);
    try {
      await apiJson(`/api/concerts/${c.id}/costs`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cost_total_ron: Number(cost.replace(/\./g, "").replace(",", ".")) }),
      });
      toast("Costul a fost salvat", "success");
      onChanged();
    } catch (err) {
      toast(errorText(err), "error");
    } finally {
      setBusy(false);
    }
  };

  const propose = async () => {
    setBusy(true);
    try {
      await apiJson(`/api/concerts/${c.id}/proposals`, { method: "POST" });
      toast("Propunerile se pregătesc…", "info");
    } catch (err) {
      toast(errorText(err), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={styles.panel} data-testid="city-panel" aria-label={`Panoul orașului ${cityName(c.city)}`}>
      <header className={styles.panelHead}>
        <h2>{cityName(c.city)} · {dayMonth(c.date)}</h2>
        <StatusPill status={pill.status} label={pill.label} />
        <DataLabel dataLabel={c.data_label} />
      </header>
      <p className="muted">{c.venue_name}</p>

      {c.played && c.reaction && (
        <p>Reacția medie a serii: <strong>{decimal(c.reaction.mean)}</strong> · momentul serii: «{c.reaction.moment.title}»
          ({decimal(c.reaction.moment.mean)})</p>
      )}

      {c.pace && (
        <>
          <dl className={styles.kpis} data-testid="pace">
            <div><dt>Vândut</dt><dd>{percent(c.pace.sold_pct)} <span className="muted">({integer(c.pace.sold_to_date)} / {integer(c.pace.capacity)})</span></dd></div>
            <div><dt>Așteptat</dt><dd>{percent(c.pace.expected_pct)}</dd></div>
            <div><dt>Raport</dt><dd>{decimal(c.pace.ratio)}</dd></div>
            <div><dt>Proiecție</dt><dd>{integer(c.pace.projected)} bilete</dd></div>
            <div><dt>Zile rămase</dt><dd>{c.pace.days_before}</dd></div>
          </dl>
          <SalesChart days={data.sales_by_day} capacity={c.capacity} breakEven={c.break_even} curveLabel={data.curve_label} />
        </>
      )}

      {isTourManager && !c.played && (
        <>
          {c.break_even_alert && (
            <div className={`${styles.alert} ${styles[`alertBox_${c.break_even_alert.level}`]}`} role="alert" data-testid="break-even-alert">
              <p>{c.break_even_alert.text}</p>
              <p className={styles.strategyTitle}>Ce poți face</p>
              <ol>
                <li>Postează un teaser din clipurile fanilor{post ? " (propunerea e mai jos)" : ""}.</li>
              </ol>
            </div>
          )}
          {c.break_even != null && !c.break_even_alert && (
            <p className="muted">Pragul de break-even: {integer(c.break_even)} bilete.</p>
          )}
          {c.cost_missing_message && (
            <div className={styles.costForm} data-testid="cost-form">
              <label className={styles.field}>
                {c.cost_missing_message}
                <input inputMode="decimal" placeholder="ex. 70.000" value={cost} onChange={(e) => setCost(e.target.value)} />
              </label>
              <button type="button" className="button" disabled={busy || !cost.trim()} onClick={saveCost}>Salvează costul</button>
            </div>
          )}
          <button type="button" className="button" disabled={busy} onClick={propose} data-testid="propose">Propune acțiuni</button>
        </>
      )}

      {(post || setlist) && (
        <div className={styles.cards}>
          {post && <PostCard key={post.id} proposal={post} canDecide={isTourManager} onDecided={onChanged} />}
          {setlist && (
            <SetlistCard key={setlist.id} proposal={setlist} planned={data.setlist} canDecide={isTourManager} onDecided={onChanged} />
          )}
        </div>
      )}
    </section>
  );
}
