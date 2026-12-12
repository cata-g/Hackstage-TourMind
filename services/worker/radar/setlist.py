"""Setlist proposal for the next concert (23 §8, #44).

1. Data (code): per song, the mean of `reactions.mean` over the tour's played concerts, weighted with
   `n_users`, without `insufficient` rows; songs without any row are "fără date".
2. The LLM proposes a new order (`contracts/json/setlist_proposal.schema.json`).
3. Code checks the schema, the 6 rules, that `changes` matches the order and that every number in the
   reasons exists in the data. On failure: one retry with the errors, then the rule-based variant.

The 6 rules block the LLM's proposal; when the tour manager edits it they are only warnings (#45 calls
`check_rules` for those). This module never writes the setlist: the proposal goes to `approvals` (#45).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import psycopg
from jsonschema.validators import Draft202012Validator

log = logging.getLogger("tourmind.radar.setlist")

PROMPT_VERSION = "setlist_v1"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MAX_MOVED = 4
FALLBACK_MAX_DISTANCE = 3
NO_PLAYED_CONCERT = "Primul concert nu are încă date"

# shorter city names, as people say them ("pe baza unui singur concert: Cluj")
CITY_SHORT = {"Cluj-Napoca": "Cluj"}


def _contracts_dir() -> Path:
    import os
    if os.environ.get("CONTRACTS_DIR"):
        return Path(os.environ["CONTRACTS_DIR"])
    return Path(__file__).resolve().parents[3] / "contracts"


def load_schema() -> dict:
    return json.loads((_contracts_dir() / "json" / "setlist_proposal.schema.json").read_text(encoding="utf-8"))


class LLMClient(Protocol):
    """The shared client from #5 (`LLMClient.complete_json`); tests pass a FakeLLM."""

    def complete_json(self, prompt: str, schema: dict, *, prompt_version: str) -> dict: ...


# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class Song:
    position: int  # 1-based, in the planned setlist
    ref: str
    title: str
    tempo: str  # slow | up
    is_encore: bool
    score: float | None = None  # weighted mean reaction; None = "fără date"
    n_concerts: int = 0

    @property
    def has_data(self) -> bool:
        return self.score is not None


@dataclass(frozen=True)
class SetlistContext:
    target_concert_id: str
    city: str
    date: date
    tour_name: str
    artist_name: str
    songs: tuple[Song, ...]  # planned order
    played: tuple[str, ...]  # short city names of the played concerts, by date
    demo_data: bool  # every played concert is demonstrativ

    @property
    def active(self) -> bool:
        return bool(self.played)

    @property
    def data_basis(self) -> str:
        n = len(self.played)
        what = "1 concert" if n == 1 else f"{n} concerte"
        details = list(self.played) + (["date demonstrative"] if self.demo_data else [])
        return f"{what} ({', '.join(details)})"

    @property
    def planned(self) -> list[str]:
        return [s.ref for s in self.songs]

    def by_ref(self) -> dict[str, Song]:
        return {s.ref: s for s in self.songs}


def weighted_scores(rows: list[tuple[str, float | None, int, bool]]) -> dict[str, tuple[float, int]]:
    """rows: (song ref, mean, n_users, insufficient), one per played concert → ref: (score, n_concerts)."""
    sums: dict[str, list[float]] = {}
    for ref, mean, n_users, insufficient in rows:
        if insufficient or mean is None or not n_users:
            continue
        acc = sums.setdefault(ref, [0.0, 0.0, 0])
        acc[0] += float(mean) * n_users
        acc[1] += n_users
        acc[2] += 1
    return {ref: (total / weight, int(n)) for ref, (total, weight, n) in sums.items()}


def load_context(conn: psycopg.Connection, target_concert_id) -> SetlistContext:
    """Planned setlist of the target concert, with the scores from the tour's played concerts before it."""
    row = conn.execute(
        """SELECT c.tour_id, c.date, v.city, t.name, t.artist_name
           FROM concerts c JOIN venues v ON v.id = c.venue_id JOIN tours t ON t.id = c.tour_id
           WHERE c.id = %s""", (target_concert_id,)).fetchone()
    if row is None:
        raise LookupError(f"concert {target_concert_id} not found")
    tour_id, concert_date, city, tour_name, artist_name = row
    played = conn.execute(
        """SELECT c.id, v.city, c.data_label FROM concerts c JOIN venues v ON v.id = c.venue_id
           WHERE c.tour_id = %s AND c.status = 'done' AND c.date < %s
             AND EXISTS (SELECT 1 FROM reactions r WHERE r.concert_id = c.id)
           ORDER BY c.date""", (tour_id, concert_date)).fetchall()
    rows = conn.execute(
        """SELECT s.ref, r.mean, r.n_users, r.insufficient FROM reactions r JOIN songs s ON s.id = r.song_id
           WHERE r.concert_id = ANY(%s)""", ([p[0] for p in played],)).fetchall()
    scores = weighted_scores(rows)
    songs = tuple(
        Song(position=pos, ref=ref, title=title, tempo=tempo, is_encore=encore,
             score=scores.get(ref, (None, 0))[0], n_concerts=scores.get(ref, (None, 0))[1])
        for pos, ref, title, tempo, encore in conn.execute(
            """SELECT sl.position, s.ref, s.title, s.tempo, sl.is_encore FROM setlist sl JOIN songs s ON s.id = sl.song_id
               WHERE sl.concert_id = %s ORDER BY sl.position""", (target_concert_id,)).fetchall())
    # positions are renumbered 1..n so gaps in `setlist.position` do not count as moves
    songs = tuple(replace(s, position=i) for i, s in enumerate(songs, start=1))
    return SetlistContext(
        target_concert_id=str(target_concert_id), city=CITY_SHORT.get(city, city), date=concert_date,
        tour_name=tour_name, artist_name=artist_name, songs=songs,
        played=tuple(CITY_SHORT.get(c, c) for _, c, _ in played),
        demo_data=bool(played) and all(label == "demonstrativ" for *_, label in played))


# ---------------------------------------------------------------- rules


@dataclass(frozen=True)
class Violation:
    rule: int  # 1–6 = the rules of 23 §8; 0 = the proposal is inconsistent (schema, changes, numbers)
    message: str


def check_rules(songs: tuple[Song, ...] | list[Song], proposed: list[str]) -> list[Violation]:
    """The 6 rules of 23 §8 for `proposed` against the planned `songs`."""
    planned = [s.ref for s in songs]
    info = {s.ref: s for s in songs}
    out: list[Violation] = []

    missing = [r for r in planned if r not in proposed]
    extra = [r for r in proposed if r not in info]
    dupes = sorted({r for r in proposed if proposed.count(r) > 1})
    if missing or extra or dupes or len(proposed) != len(planned):
        parts = ([f"lipsesc {', '.join(missing)}"] if missing else []) + \
                ([f"piese noi: {', '.join(extra)}"] if extra else []) + \
                ([f"de mai multe ori: {', '.join(dupes)}"] if dupes else [])
        out.append(Violation(1, "Aceleași piese, doar în altă ordine: " + ("; ".join(parts) or "alt număr de piese")))
        return out  # the other rules assume the same songs

    encore = [s.ref for s in songs if s.is_encore]
    if encore and proposed[-len(encore):] != encore:
        out.append(Violation(2, f"Piesele de bis ({', '.join(encore)}) trebuie să rămână la final, în aceeași ordine."))
    if proposed[0] != planned[0]:
        out.append(Violation(3, f"Piesa de deschidere ({planned[0]}) trebuie să rămână prima."))
    for i in range(len(proposed) - 2):
        trio = proposed[i:i + 3]
        if all(info[r].tempo == "slow" for r in trio):
            out.append(Violation(4, f"Trei piese lente una după alta: {', '.join(trio)} (pozițiile {i + 1}–{i + 3})."))
            break
    moved = [r for i, r in enumerate(proposed) if planned[i] != r]
    if len(moved) > MAX_MOVED:
        out.append(Violation(5, f"Se mută {len(moved)} piese; cel mult {MAX_MOVED} își pot schimba poziția."))
    no_data_moved = [r for r in moved if not info[r].has_data]
    if no_data_moved:
        out.append(Violation(6, f"Piese fără date mutate: {', '.join(no_data_moved)}."))
    return out


def expected_changes(planned: list[str], proposed: list[str]) -> dict[str, tuple[int, int]]:
    return {r: (planned.index(r) + 1, i + 1) for i, r in enumerate(proposed) if planned.index(r) != i}


_NUMBER = re.compile(r"(?<![\w,.])(\d+(?:[.,]\d+)?)(\s*%)?")


def numbers_in(text: str) -> list[tuple[str, bool]]:
    """Numbers as written (Romanian decimal comma), with whether a % follows."""
    return [(m.group(1), bool(m.group(2))) for m in _NUMBER.finditer(text)]


def unknown_numbers(text: str, ctx: SetlistContext) -> list[str]:
    """Numbers in `text` that are not in the data: scores (at the precision written), positions, counts.

    Local until the shared `check_numbers` of #5 lands.
    """
    scores = [s.score for s in ctx.songs if s.score is not None]
    integers = set(range(1, len(ctx.songs) + 1)) | {s.n_concerts for s in ctx.songs} | {len(ctx.played)}
    bad = []
    for raw, pct in numbers_in(text):
        value = float(raw.replace(",", "."))
        decimals = len(raw.replace(",", ".").partition(".")[2])
        if pct:
            ok = any(round(s * 100, decimals) == value for s in scores)
        elif decimals == 0:
            ok = int(value) in integers
        else:
            ok = any(round(s, decimals) == value for s in scores)
        if not ok:
            bad.append(raw)
    return bad


def check_proposal(ctx: SetlistContext, proposal: dict, schema: dict | None = None) -> list[Violation]:
    """Everything that blocks an LLM proposal: schema, the 6 rules, `changes`, numbers in reasons."""
    schema = schema or load_schema()
    errors = sorted(Draft202012Validator(schema).iter_errors(proposal), key=lambda e: list(e.absolute_path))
    if errors:
        return [Violation(0, f"schema: {'/'.join(map(str, e.absolute_path)) or '(rădăcină)'}: {e.message}")
                for e in errors]
    out = check_rules(ctx.songs, proposal["setlist"])
    if any(v.rule == 1 for v in out):
        return out
    want = expected_changes(ctx.planned, proposal["setlist"])
    got = {}
    for change in proposal["changes"]:
        if change["song"] in got:
            out.append(Violation(0, f"`changes` are piesa {change['song']} de două ori."))
        got[change["song"]] = (change["from"], change["to"])
    for ref, (frm, to) in want.items():
        if ref not in got:
            out.append(Violation(0, f"`changes` nu conține piesa mutată {ref} ({frm} → {to})."))
        elif got[ref] != (frm, to):
            out.append(Violation(0, f"`changes`: {ref} se mută de pe {frm} pe {to}, nu {got[ref][0]} → {got[ref][1]}."))
    for ref in got.keys() - want.keys():
        out.append(Violation(0, f"`changes` conține {ref}, care nu își schimbă poziția."))
    for change in proposal["changes"]:
        bad = unknown_numbers(change["reason"], ctx)
        if bad:
            out.append(Violation(0, f"Motivul pentru {change['song']} are numere care nu sunt în date: {', '.join(bad)}."))
    return out


# ---------------------------------------------------------------- rule-based variant


def _fmt(score: float) -> str:
    return f"{score:.2f}".replace(".", ",")


def _slow_blocks(songs: tuple[Song, ...]) -> list[list[Song]]:
    """Runs of two or more consecutive slow songs."""
    blocks, run = [], []
    for s in songs:
        if s.tempo == "slow":
            run.append(s)
        else:
            if len(run) >= 2:
                blocks.append(run)
            run = []
    if len(run) >= 2:
        blocks.append(run)
    return blocks


def rule_based(ctx: SetlistContext) -> dict:
    """In the slow block with the lowest mean, swap its weakest song with the best up-tempo song at most 3
    positions away (23 §8). No slow block, or no swap that keeps the 6 rules: no change."""
    songs = ctx.songs
    blocks = [b for b in _slow_blocks(songs) if any(s.has_data for s in b)]
    proposal = {"target_concert_id": ctx.target_concert_id, "data_basis": ctx.data_basis,
                "previous_setlist": ctx.planned, "setlist": ctx.planned, "changes": []}
    if not blocks:
        return proposal

    def block_mean(block):
        scored = [s.score for s in block if s.has_data]
        return sum(scored) / len(scored)

    block = min(blocks, key=block_mean)
    weakest = min((s for s in block if s.has_data), key=lambda s: s.score)
    candidates = sorted(
        (s for s in songs if s.tempo == "up" and s.has_data and not s.is_encore and s.position != 1
         and abs(s.position - weakest.position) <= FALLBACK_MAX_DISTANCE),
        key=lambda s: s.score, reverse=True)
    for best in candidates:
        order = ctx.planned.copy()
        i, j = weakest.position - 1, best.position - 1
        order[i], order[j] = order[j], order[i]
        if check_rules(songs, order):
            continue
        names = "–".join(s.title for s in block)
        proposal["setlist"] = order
        proposal["changes"] = sorted([
            {"song": best.ref, "from": best.position, "to": weakest.position,
             "reason": f"{best.title} ({_fmt(best.score)}) rupe blocul lent {names}, "
                       f"cel cu reacția cea mai slabă."},
            {"song": weakest.ref, "from": weakest.position, "to": best.position,
             "reason": f"{weakest.title} ({_fmt(weakest.score)}) a fost piesa cea mai slabă din blocul lent; "
                       f"rămâne în concert, între piese ritmate."},
        ], key=lambda c: c["to"])
        return proposal
    return proposal


# ---------------------------------------------------------------- LLM, retry, fallback


@dataclass
class SetlistResult:
    status: str  # proposed | inactive
    proposal: dict | None
    source: str | None  # llm | rules
    attempts: int = 0
    errors: list[list[str]] = field(default_factory=list)  # violations per failed attempt
    message: str | None = None
    prompt_version: str = PROMPT_VERSION


def llm_input(ctx: SetlistContext) -> list[dict]:
    return [{"position": s.position, "ref": s.ref, "title": s.title, "tempo": s.tempo, "is_encore": s.is_encore,
             "score": None if s.score is None else round(s.score, 2), "n_concerts": s.n_concerts}
            for s in ctx.songs]


def build_prompt(ctx: SetlistContext, errors: list[str] | None = None) -> str:
    template = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
    prompt = template.format(
        tour_name=ctx.tour_name, artist_name=ctx.artist_name, city=ctx.city, date=ctx.date.isoformat(),
        data_basis=ctx.data_basis, target_concert_id=ctx.target_concert_id,
        songs_json=json.dumps(llm_input(ctx), ensure_ascii=False, indent=1))
    if errors:
        prompt += ("\n\nPropunerea anterioară a fost respinsă de verificare. Corectează:\n"
                   + "\n".join(f"- {e}" for e in errors))
    return prompt


def _normalize(ctx: SetlistContext, raw: Any) -> Any:
    """The facts are code's, not the model's: id, data basis and previous order are set here."""
    if isinstance(raw, dict):
        return {**raw, "target_concert_id": ctx.target_concert_id, "data_basis": ctx.data_basis,
                "previous_setlist": ctx.planned}
    return raw


def propose_setlist(ctx: SetlistContext, llm: LLMClient | None, *, max_attempts: int = 2) -> SetlistResult:
    if not ctx.active:
        return SetlistResult(status="inactive", proposal=None, source=None, message=NO_PLAYED_CONCERT)
    schema = load_schema()
    result = SetlistResult(status="proposed", proposal=None, source=None)
    feedback: list[str] | None = None
    while llm is not None and result.attempts < max_attempts:
        result.attempts += 1
        try:
            raw = llm.complete_json(build_prompt(ctx, feedback), schema, prompt_version=PROMPT_VERSION)
        except Exception as exc:  # unavailable or timed out: straight to the rule-based variant (20 §6)
            log.info(json.dumps({"event": "setlist_llm_unavailable", "error": f"{type(exc).__name__}: {exc}"}))
            result.errors.append([f"LLM indisponibil: {type(exc).__name__}"])
            break
        proposal = _normalize(ctx, raw)
        violations = check_proposal(ctx, proposal, schema) if isinstance(proposal, dict) else \
            [Violation(0, "răspunsul nu e un obiect JSON")]
        if not violations:
            result.proposal, result.source = proposal, "llm"
            return result
        feedback = [f"Regula {v.rule}: {v.message}" if v.rule else v.message for v in violations]
        result.errors.append(feedback)
    result.proposal, result.source = rule_based(ctx), "rules"
    return result


def setlist_proposal(conn: psycopg.Connection, target_concert_id, llm: LLMClient | None) -> SetlistResult:
    """Entry point for the `radar_proposals` graph (#45)."""
    return propose_setlist(load_context(conn, target_concert_id), llm)
