"use client";
// Show Report (20 §4, §9): one page, top to bottom — figures, summary, energy curve, reaction per song, moment of the
// night, what worked and what did not, the team's issues. Tour manager, artist and label read it; only the tour
// manager generates it, once the concert is over.
import { useCallback, useEffect, useState } from "react";
import { DemoDataBadge } from "@/components/DemoDataBadge";
import { useSession } from "@/components/SessionProvider";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusPill } from "@/components/StatusPill";
import { ApiError, apiJson } from "@/lib/api";
import { useEvents } from "@/lib/useEvents";
import { minuteOf } from "./chart";
import { EnergyCurve } from "./EnergyCurve";
import { decimal, integer, longDate, momentPhrase, pct, SEVERITY } from "./format";
import { MomentModal, clipSrc } from "./MomentModal";
import { SongBars } from "./SongBars";
import type { ConcertOption, MomentClips, ReportPeak, ReportResponse, ShowReport } from "./types";
import styles from "./report.module.css";

const READ_ROLES = ["tour_manager", "artist", "label"];
const NO_MATERIAL = "Nu există materiale de la public pentru acest concert";
const NOT_ENOUGH = "Datele nu ajung pentru o comparație între piese.";
const END_HINT = "Butonul devine activ după ce marchezi „Concertul s-a încheiat” în Tour Memory.";

const errorText = (err: unknown) =>
  err instanceof ApiError && typeof err.detail === "string" ? err.detail : "Nu pot încărca raportul.";

function defaultConcert(concerts: ConcertOption[]): string | null {
  return ([...concerts].reverse().find((c) => c.played) ?? concerts[0])?.id ?? null;
}

const hasMaterial = (r: ShowReport) => Boolean(r.kpis.participants || r.kpis.clips || r.kpis.photos);

function Figures({ report }: { report: ShowReport }) {
  const k = report.kpis;
  const tiles: [string, string, string?][] = [
    ["Spectatori", k.tickets_sold == null ? "–" : `${integer(k.tickets_sold)} / ${integer(k.capacity)}`, "bilete vândute / capacitate"],
    ["Participanți Tour Memory", integer(k.participants), k.participants_pct == null ? undefined : `${pct(k.participants_pct)} din spectatori`],
    ["Materiale", `${integer(k.clips)} clipuri`, `${integer(k.photos)} poze${k.synced_pct == null ? "" : ` · ${pct(k.synced_pct)} clipuri sincronizate`}`],
    ["Acoperire", k.coverage_pct == null ? "–" : pct(k.coverage_pct), "din minutele concertului, cu cel puțin o sursă"],
    ["Reacția medie a serii", k.mean_reaction == null ? "–" : decimal(k.mean_reaction), "scor 0–1"],
  ];
  return (
    <dl className={styles.tiles} data-testid="report-figures">
      {tiles.map(([label, value, note]) => (
        <div key={label} className={styles.tile}>
          <dt>{label}</dt>
          <dd><span className={styles.tileValue}>{value}</span>{note && <span className="muted">{note}</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

function MomentOfNight({ report, concertId, withClips }: { report: ShowReport; concertId: string; withClips: boolean }) {
  const m = report.moment_of_night;
  const [clips, setClips] = useState<MomentClips | null>(null);
  useEffect(() => {
    setClips(null);
    if (!m || !withClips) return;
    let alive = true;
    apiJson<MomentClips>(`/api/concerts/${concertId}/moments?t=${m.t}`).then((d) => alive && setClips(d)).catch(() => {});
    return () => { alive = false; };
  }, [concertId, m, withClips]);
  if (!m) return null;
  const best = clips?.clips[0]; // ordered by sync confidence: the best clip of the moment
  return (
    <section className={styles.card} data-testid="moment-of-night">
      <h2>Momentul serii</h2>
      <p className={styles.moment}>
        {momentPhrase(m.song, m.section).replace(/^./, (c) => c.toUpperCase())}, minutul {minuteOf(m.t)} · reacție {decimal(m.reaction)}
      </p>
      {withClips && clips && !best && <p className="muted" data-testid="moment-of-night-message">{clips.message}</p>}
      {best?.url && (
        <video className={styles.momentVideo} src={clipSrc(best.url, best.start_s)} controls muted playsInline preload="metadata"
          data-testid="moment-of-night-clip" onLoadedMetadata={(e) => { e.currentTarget.currentTime = best.start_s; }} />
      )}
    </section>
  );
}

function Ranking({ report }: { report: ShowReport }) {
  const mean = Object.fromEntries(report.songs.map((s) => [s.title, s.mean]));
  const item = (title: string) => <li key={title}>{title}{mean[title] != null && <> · <strong>{decimal(mean[title]!)}</strong></>}</li>;
  if (!report.top.length) return <section className={styles.card}><h2>Ce a mers și ce nu</h2><p data-testid="not-enough">{NOT_ENOUGH}</p></section>;
  return (
    <section className={styles.card} data-testid="ranking">
      <h2>Ce a mers și ce nu</h2>
      <div className={styles.twoCols}>
        <div><h3>Primele {report.top.length}</h3><ol data-testid="top-songs">{report.top.map(item)}</ol></div>
        {report.weakest.length > 0 && (
          <div>
            <h3>Cele mai slabe {report.weakest.length}</h3>
            <ol data-testid="weakest-songs">{report.weakest.map(item)}</ol>
            {report.weakest_consecutive && <p className="muted" data-testid="weakest-consecutive">Cântate una după alta.</p>}
          </div>
        )}
      </div>
    </section>
  );
}

function Issues({ report }: { report: ShowReport }) {
  return (
    <section className={styles.card} data-testid="issues">
      <h2>Problemele echipei</h2>
      {report.issues.length === 0 ? <p className="muted">Echipa n-a notat probleme.</p> : (
        <ul className={styles.issues}>
          {report.issues.map((i) => (
            <li key={`${i.time}-${i.text}`}>
              <span className={styles.issueTime}>{i.time}</span>
              <StatusPill status={SEVERITY[i.severity].status} label={SEVERITY[i.severity].label} />
              <span>{i.text}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function ReportScreen() {
  const { status, tour, reload: reloadSession } = useSession();
  const [concerts, setConcerts] = useState<ConcertOption[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [data, setData] = useState<ReportResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [peak, setPeak] = useState<ReportPeak | null>(null);
  const role = tour?.role;

  const loadConcerts = useCallback(async () => {
    if (!tour) return;
    try {
      const d = await apiJson<{ concerts: ConcertOption[] }>(`/api/tours/${tour.tour_id}/radar`);
      setConcerts(d.concerts);
      setSelected((s) => (s && d.concerts.some((c) => c.id === s) ? s : defaultConcert(d.concerts)));
    } catch (err) {
      setError(errorText(err));
    }
  }, [tour]);

  const loadReport = useCallback(async () => {
    if (!selected) return;
    try {
      setData(await apiJson<ReportResponse>(`/api/concerts/${selected}/report`));
      setError(null);
    } catch (err) {
      setError(errorText(err));
    }
  }, [selected]);

  useEffect(() => { loadConcerts(); }, [loadConcerts]);
  useEffect(() => { setData(null); setNotice(null); setPeak(null); loadReport(); }, [loadReport]);

  // the job's end (and a concert marked as over) arrive as events: the page follows without a reload
  useEvents({ concertId: selected ?? undefined }, (event) => {
    if (event.type === "job" && event.status === "done") { setGenerating(false); setNotice(null); }
    if (event.type === "job" || event.type === "concert") loadReport();
  });

  const generate = async () => {
    if (!selected) return;
    setGenerating(true);
    try {
      await apiJson(`/api/concerts/${selected}/report`, { method: "POST" });
      setNotice("Raportul se generează; apare aici imediat ce e gata.");
    } catch (err) {
      setGenerating(false);
      setNotice(errorText(err));
    }
  };

  if (status === "loading") return <p className="muted">Se încarcă…</p>;
  if (status === "anonymous") return <EmptyState title="Autentifică-te ca să vezi raportul" />;
  if (status === "error") return <ErrorState message="Nu pot încărca datele turneului." onRetry={reloadSession} />;
  if (!tour) return <EmptyState title="Niciun turneu" />;
  if (!role || !READ_ROLES.includes(role)) return <EmptyState title="Raportul e pentru tour manager, artist și label" />;
  if (error && !concerts) return <ErrorState message={error} onRetry={loadConcerts} />;
  if (!concerts) return <p className="muted">Se încarcă…</p>;
  if (concerts.length === 0) return <EmptyState title="Turneul nu are încă concerte" />;

  const report = data?.report?.data ?? null;
  const isManager = role === "tour_manager";
  const material = report ? hasMaterial(report) : false;

  return (
    <div className={styles.screen}>
      <div className={styles.toolbar}>
        <label>
          Concertul{" "}
          <select value={selected ?? ""} onChange={(e) => setSelected(e.target.value)} data-testid="concert-select">
            {concerts.map((c) => <option key={c.id} value={c.id}>{c.city} · {longDate(c.date)}</option>)}
          </select>
        </label>
        {isManager && data && (
          <span className={styles.generate}>
            <button type="button" className="button" onClick={generate}
              disabled={data.status !== "done" || generating} data-testid="generate-report">
              {data.report ? "Regenerează raportul" : "Generează raportul"}
            </button>
            {data.status !== "done" && <span className="muted" data-testid="generate-hint">{END_HINT}</span>}
          </span>
        )}
      </div>
      {notice && <p className={styles.notice} role="status">{notice}</p>}
      {error && concerts && <ErrorState message={error} onRetry={loadReport} />}
      {!data && !error && <p className="muted">Se încarcă…</p>}
      {data && !report && (
        <EmptyState title="Raportul nu a fost generat încă">
          {isManager ? (data.status === "done" ? "Apasă „Generează raportul”." : END_HINT) : "Îl generează tour managerul după concert."}
        </EmptyState>
      )}
      {data && report && (
        <>
          <header className={styles.head} data-testid="report-head">
            <div>
              <h2>{report.concert.city} · {report.concert.venue}</h2>
              <p className="muted">{longDate(report.concert.date)}{data.report?.created_at && <> · generat {new Date(data.report.created_at).toLocaleString("ro-RO")}</>}</p>
            </div>
            {report.concert.data_label === "demonstrativ" && <DemoDataBadge />}
          </header>
          <Figures report={report} />
          {data.report?.summary_text && (
            <section className={styles.summary} data-testid="report-summary">
              <h2>Pe scurt</h2>
              <p>{data.report.summary_text}</p>
            </section>
          )}
          {!material ? (
            <>
              <p className={styles.card} data-testid="no-material">{NO_MATERIAL}.</p>
              <section className={styles.card} data-testid="performed-setlist">
                <h2>Setlistul cântat</h2>
                <ol>{report.songs.map((s) => <li key={s.position}>{s.title}</li>)}</ol>
              </section>
            </>
          ) : (
            <>
              <section className={styles.card}>
                <h2>{report.peaks[0] ? `Energia a atins vârful la minutul ${minuteOf(report.peaks[0].t)}, pe «${report.peaks[0].song}»` : "Curba de energie"}</h2>
                <EnergyCurve timeline={data.timeline} songs={report.songs} peaks={report.peaks}
                  onPeak={role === "label" ? undefined : setPeak} />
              </section>
              <section className={styles.card}>
                <h2>Reacția pe piese, în ordinea setlistului</h2>
                <SongBars songs={report.songs} mean={report.kpis.mean_reaction} />
              </section>
              <MomentOfNight report={report} concertId={data.concert_id} withClips={role !== "label"} />
              <Ranking report={report} />
            </>
          )}
          <Issues report={report} />
        </>
      )}
      {peak && data && <MomentModal concertId={data.concert_id} peak={peak} onClose={() => setPeak(null)} />}
    </div>
  );
}
