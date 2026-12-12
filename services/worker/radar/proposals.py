"""The `radar_proposals` graph (23 §9, §10, #45): setlist (#44) + promotion post, saved for a human decision.

Graph (LangGraph): load_context → setlist → post → save. `save` writes the proposals to `approvals` with
`status = 'proposed'` and the graph stops there: the pause for the human is the approvals row, and the
decision (`POST /api/approvals/{id}/decision`) is the resume, in the API. Nothing is published, sent or
changed here: the setlist only changes when the tour manager approves it.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

import psycopg
from jsonschema.validators import Draft202012Validator
from langgraph.graph import END, START, StateGraph
from psycopg.types.json import Jsonb
from tourmind_common.events import publish

from . import setlist as setlist_mod
from .setlist import LLMClient, _contracts_dir

log = logging.getLogger("tourmind.radar.proposals")

PROMPT_VERSION = "post_v1"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
PLATFORMS = ["instagram_reels", "tiktok"]
POST_WEEKDAYS = (1, 2, 3)  # Tuesday, Wednesday, Thursday
POST_HOUR = time(19, 0)
MAX_CAPTION = 150
MAX_HASHTAGS = 5
NO_TEASER = "fără teaser"
# claims allowed only when the share sold supports them (23 §9)
SCARCITY = ("ultimele bilete", "ultimele locuri", "sold out", "aproape plin", "aproape sold out", "se termină biletele")
SCARCITY_MIN_SOLD = 0.9
TEASER_USABLE = ("ready", "draft", "approved")

MONTHS = ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
          "octombrie", "noiembrie", "decembrie")


def load_schema() -> dict:
    return json.loads((_contracts_dir() / "json" / "post_proposal.schema.json").read_text(encoding="utf-8"))


def ro_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def next_post_slot(today: date, tz: str) -> str:
    """First Tuesday, Wednesday or Thursday after `today`, at 19:00 local time (23 §9)."""
    day = today + timedelta(days=1)
    while day.weekday() not in POST_WEEKDAYS:
        day += timedelta(days=1)
    return datetime.combine(day, POST_HOUR, tzinfo=ZoneInfo(tz)).isoformat()


def hashtag(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "#" + "".join(w[:1].upper() + w[1:] for w in re.split(r"[^0-9A-Za-z]+", ascii_text) if w)


# ---------------------------------------------------------------- context


@dataclass(frozen=True)
class PostContext:
    target_concert_id: str
    city: str
    date: date
    timezone: str
    tour_name: str
    artist_name: str
    artist_tone: str | None
    capacity: int
    sold_to_date: int
    days_before: int
    today: date
    teaser_render_id: str | None
    source_concert_id: str | None
    source_city: str | None

    @property
    def sold_pct(self) -> float:
        return self.sold_to_date / self.capacity if self.capacity else 0.0

    @property
    def sold_out(self) -> bool:
        return self.capacity > 0 and self.sold_to_date >= self.capacity

    @property
    def date_text(self) -> str:
        return ro_date(self.date)

    def facts(self) -> dict[str, Any]:
        """The fields code sets, whatever the model answers."""
        return {
            "target_concert_id": self.target_concert_id,
            "source_concert_id": self.source_concert_id,
            "teaser_render_id": self.teaser_render_id,
            "platforms": list(PLATFORMS),
            "proposed_at": next_post_slot(self.today, self.timezone),
            "targeting_note": f"Promovează în zona {self.city}.",
            "note": None if self.teaser_render_id else NO_TEASER,
        }


def load_post_context(conn: psycopg.Connection, concert_id, today: date) -> PostContext:
    row = conn.execute(
        """SELECT c.tour_id, c.date, c.timezone, v.city, v.capacity_total, t.name, t.artist_name, t.artist_tone
           FROM concerts c JOIN venues v ON v.id = c.venue_id JOIN tours t ON t.id = c.tour_id WHERE c.id = %s""",
        (concert_id,)).fetchone()
    if row is None:
        raise LookupError(f"concert {concert_id} not found")
    tour_id, concert_date, tz, city, capacity, tour_name, artist_name, tone = row
    sold = conn.execute("SELECT coalesce(sum(sold), 0) FROM ticket_sales WHERE concert_id = %s AND date <= %s",
                        (concert_id, today)).fetchone()[0]
    # the most recent usable teaser that promotes this concert (11 §5.3)
    teaser = conn.execute(
        """SELECT r.id, r.concert_id, v.city FROM renders r
           JOIN concerts c ON c.id = r.concert_id JOIN venues v ON v.id = c.venue_id
           WHERE r.kind = 'teaser' AND r.target_concert_id = %s AND r.status = ANY(%s)
           ORDER BY r.created_at DESC LIMIT 1""", (concert_id, list(TEASER_USABLE))).fetchone()
    if teaser:
        teaser_id, source_id, source_city = teaser
    else:
        # no teaser: the source would be the latest played concert with opt-in material (text only for now)
        teaser_id = None
        source = conn.execute(
            """SELECT c.id, v.city FROM concerts c JOIN venues v ON v.id = c.venue_id
               WHERE c.tour_id = %s AND c.date <= %s AND c.id <> %s AND EXISTS (
                   SELECT 1 FROM media m WHERE m.concert_id = c.id AND m.consent_promo AND NOT m.hidden)
               ORDER BY c.date DESC LIMIT 1""", (tour_id, today, concert_id)).fetchone()
        source_id, source_city = source if source else (None, None)
    short = setlist_mod.CITY_SHORT
    return PostContext(
        target_concert_id=str(concert_id), city=short.get(city, city), date=concert_date, timezone=tz,
        tour_name=tour_name, artist_name=artist_name, artist_tone=tone, capacity=capacity, sold_to_date=int(sold),
        days_before=(concert_date - today).days, today=today,
        teaser_render_id=str(teaser_id) if teaser_id else None,
        source_concert_id=str(source_id) if source_id else None,
        source_city=short.get(source_city, source_city) if source_city else None)


# ---------------------------------------------------------------- checks


def _allowed_numbers(ctx: PostContext) -> set[int]:
    pct = round(ctx.sold_pct * 100)
    return {ctx.date.day, ctx.date.month, ctx.date.year, ctx.days_before, pct, ctx.sold_to_date, ctx.capacity}


def check_post(ctx: PostContext, proposal: dict, schema: dict | None = None) -> list[str]:
    """Code checks of 23 §9: schema, city and date of the promoted concert, length, numbers, no false claims."""
    schema = schema or load_schema()
    errors = sorted(Draft202012Validator(schema).iter_errors(proposal), key=lambda e: list(e.absolute_path))
    if errors:
        return [f"schema: {'/'.join(map(str, e.absolute_path)) or '(rădăcină)'}: {e.message}" for e in errors]
    caption = proposal["caption"]
    out = []
    if ctx.city not in caption:
        out.append(f"Textul trebuie să pomenească orașul „{ctx.city}”.")
    if ctx.date_text not in caption:
        out.append(f"Textul trebuie să pomenească data „{ctx.date_text}”.")
    if "#" in caption:
        out.append("Hashtag-urile stau în `hashtags`, nu în text.")
    if len(caption) > MAX_CAPTION:
        out.append(f"Textul are {len(caption)} caractere; cel mult {MAX_CAPTION}.")
    allowed = _allowed_numbers(ctx)
    bad = [n for n in re.findall(r"\d+(?:[.,]\d+)?", caption)
           if not (n.isdigit() and int(n) in allowed)]
    if bad:
        out.append(f"Numere care nu sunt în date: {', '.join(bad)}.")
    lowered = caption.lower()
    if ctx.sold_pct < SCARCITY_MIN_SOLD:
        claims = [c for c in SCARCITY if c in lowered]
        if claims:
            out.append(f"„{claims[0]}” nu e susținut de date: s-a vândut {round(ctx.sold_pct * 100)}%.")
    return out


# ---------------------------------------------------------------- the post


def template_post(ctx: PostContext) -> dict:
    """Fixed text, filled from the data: used when the model is unavailable or fails twice."""
    if ctx.source_city and ctx.source_city != ctx.city:
        caption = f"Așa a sunat {ctx.source_city}. {ctx.city}, pe {ctx.date_text} e rândul vostru. Bilete în bio."
    else:
        caption = f"{ctx.city}, ne vedem pe {ctx.date_text}! Bilete în bio."
    tags = []
    for tag in (hashtag(ctx.artist_name), hashtag(ctx.tour_name), hashtag(ctx.city)):
        if len(tag) > 1 and tag not in tags:
            tags.append(tag)
    return {**ctx.facts(), "caption": caption, "hashtags": tags[:MAX_HASHTAGS]}


def build_post_prompt(ctx: PostContext, errors: list[str] | None = None) -> str:
    template = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
    data = {**ctx.facts(), "city": ctx.city, "date": ctx.date.isoformat(), "date_text": ctx.date_text,
            "days_before": ctx.days_before, "sold_pct": round(ctx.sold_pct * 100), "source_city": ctx.source_city,
            "tour_name": ctx.tour_name, "artist_name": ctx.artist_name}
    teaser_text = (f"Postarea folosește teaserul făcut din clipurile fanilor de la concertul din {ctx.source_city}."
                   if ctx.teaser_render_id and ctx.source_city else "Postarea nu are teaser: doar text.")
    source_rule = f" și orașul concertului sursă, {ctx.source_city}" if ctx.teaser_render_id and ctx.source_city else ""
    prompt = template.format(tour_name=ctx.tour_name, artist_name=ctx.artist_name,
                             artist_tone=ctx.artist_tone or "cald, direct", city=ctx.city, date_text=ctx.date_text,
                             teaser_text=teaser_text, source_rule=source_rule,
                             data_json=json.dumps(data, ensure_ascii=False, indent=1))
    if errors:
        prompt += "\n\nTextul anterior a fost respins de verificare. Corectează:\n" + "\n".join(f"- {e}" for e in errors)
    return prompt


@dataclass
class PostResult:
    proposal: dict | None
    source: str | None  # llm | template | None when skipped
    attempts: int = 0
    errors: list | None = None
    skipped: str | None = None  # reason when no post is proposed
    prompt_version: str = PROMPT_VERSION


def propose_post(ctx: PostContext, llm: LLMClient | None, *, max_attempts: int = 2) -> PostResult:
    schema = load_schema()
    result = PostResult(proposal=None, source=None, errors=[])
    feedback = None
    while llm is not None and result.attempts < max_attempts:
        result.attempts += 1
        try:
            raw = llm.complete_json(build_post_prompt(ctx, feedback), schema, prompt_version=PROMPT_VERSION)
        except Exception as exc:  # unavailable: straight to the template
            result.errors.append([f"LLM indisponibil: {type(exc).__name__}"])
            break
        proposal = {**raw, **ctx.facts()} if isinstance(raw, dict) else raw
        feedback = check_post(ctx, proposal, schema) if isinstance(proposal, dict) else ["răspunsul nu e un obiect JSON"]
        if not feedback:
            result.proposal, result.source = proposal, "llm"
            return result
        result.errors.append(feedback)
    result.proposal, result.source = template_post(ctx), "template"
    return result


# ---------------------------------------------------------------- the graph


class ProposalsState(TypedDict, total=False):
    concert_id: str
    trigger: str  # manual | auto
    today: str
    requested_by: str | None
    context: PostContext
    setlist: dict
    post: dict
    approval_ids: dict


def build_graph(conn: psycopg.Connection, llm: LLMClient | None):
    def load_context(state: ProposalsState) -> ProposalsState:
        return {"context": load_post_context(conn, state["concert_id"], date.fromisoformat(state["today"]))}

    def setlist_node(state: ProposalsState) -> ProposalsState:
        result = setlist_mod.setlist_proposal(conn, state["concert_id"], llm)
        return {"setlist": {"status": result.status, "proposal": result.proposal, "source": result.source,
                            "attempts": result.attempts, "message": result.message}}

    def post_node(state: ProposalsState) -> ProposalsState:
        ctx = state["context"]
        if ctx.sold_out and state.get("trigger") == "auto":
            # sold out: no automatic post; the button stays available (23 §16)
            return {"post": {"skipped": "sold out", "proposal": None, "source": None}}
        result = propose_post(ctx, llm)
        return {"post": {"skipped": None, "proposal": result.proposal, "source": result.source,
                         "attempts": result.attempts}}

    def save(state: ProposalsState) -> ProposalsState:
        ids = {}
        with conn.transaction():
            if state["setlist"]["status"] == "proposed":
                ids["setlist"] = str(conn.execute(
                    "INSERT INTO approvals (concert_id, kind, payload, proposed_by) VALUES (%s, 'setlist', %s, 'agent')"
                    " RETURNING id", (state["concert_id"], Jsonb(state["setlist"]["proposal"]))).fetchone()[0])
            post = state["post"].get("proposal")
            if post:
                ids["post"] = str(conn.execute(
                    "INSERT INTO approvals (concert_id, kind, ref_id, payload, proposed_by)"
                    " VALUES (%s, 'post', %s, %s, 'agent') RETURNING id",
                    (state["concert_id"], post["teaser_render_id"], Jsonb(post))).fetchone()[0])
            publish(conn, "proposals", concert_id=state["concert_id"], approvals=ids)
        return {"approval_ids": ids}

    graph = StateGraph(ProposalsState)
    graph.add_node("load_context", load_context)
    graph.add_node("setlist", setlist_node)
    graph.add_node("post", post_node)
    graph.add_node("save", save)
    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "setlist")
    graph.add_edge("setlist", "post")
    graph.add_edge("post", "save")
    graph.add_edge("save", END)  # then the human decides (approvals.status = 'proposed')
    return graph.compile()


def run_radar_proposals(conn: psycopg.Connection, concert_id, *, today: date, trigger: str = "manual",
                        llm: LLMClient | None = None, requested_by: str | None = None) -> ProposalsState:
    state = build_graph(conn, llm).invoke({"concert_id": str(concert_id), "trigger": trigger,
                                           "today": today.isoformat(), "requested_by": requested_by})
    log.info(json.dumps({"event": "radar_proposals_saved", "concert_id": str(concert_id),
                         "approvals": state.get("approval_ids"), "setlist_source": state["setlist"]["source"],
                         "post_source": state["post"].get("source")}))
    return state
