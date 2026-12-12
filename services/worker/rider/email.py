"""The email to the venue (21 §5.4, #37): written by the LLM from the structured audit, checked by code.

- Greeting, what is missing (red), what needs confirming (yellow), what the band brings, the request to confirm by
  the concert date minus 7 days, the tour manager's signature. Language: `venues.language`.
- Subject: „{artist} · {city}, {DD.MM.YYYY}: confirmări tehnice”.
- Check: every red and yellow element must appear in the text (its label, its normalized name or one of its
  aliases) and the deadline must be there. Otherwise the fixed template, filled in from the list (no retry: 21 §5.4).
- It is never sent automatically: the tour manager copies it or opens it in their email client.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from llm import LLMClient, retry_then_fallback

from rider.normalize import aliases, squash

PROMPT_VERSION = "email_v1"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
TEMPLATE = "template"
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["body"],
    "properties": {"body": {"type": "string", "minLength": 50, "maxLength": 6000}},
}


@dataclass
class EmailInput:
    artist: str
    city: str
    venue: str
    concert_date: date
    language: str
    contact_name: str | None
    tour_manager: str | None
    has_sheet: bool
    red: list[dict] = field(default_factory=list)  # {label, qty, item_normalized, reason, venue_value}
    yellow: list[dict] = field(default_factory=list)
    band: list[dict] = field(default_factory=list)

    @property
    def deadline(self) -> date:
        return self.concert_date - timedelta(days=7)


@dataclass
class Email:
    subject: str
    body: str
    source: str  # "llm" | "template"
    attempts: int = 0
    missing: list[str] = field(default_factory=list)  # what the rejected LLM text left out


def ddmmyyyy(day: date) -> str:
    return day.strftime("%d.%m.%Y")


def subject(data: EmailInput) -> str:
    return f"{data.artist} · {data.city}, {ddmmyyyy(data.concert_date)}: confirmări tehnice"


def tokens(check: dict) -> set[str]:
    """What counts as naming the element in the text: its label, its normalized key and the key's aliases."""
    key = check["item_normalized"]
    out = {squash(check["label"]), key}
    out |= {variant for variant, k in aliases().items() if k == key}
    return {t for t in out if len(t) >= 2}


def missing_elements(body: str, data: EmailInput) -> list[str]:
    text = squash(body)
    missing = [c["label"] for c in data.red + data.yellow if not any(t in text for t in tokens(c))]
    if ddmmyyyy(data.deadline) not in body:
        missing.append(f"termenul {ddmmyyyy(data.deadline)}")
    return missing


def _line(c: dict) -> str:
    return f"- {c['qty']} × {c['label']}: {c['reason']}"


def template(data: EmailInput) -> str:
    """The fixed template, filled in from the list: it always names every red and yellow element."""
    if data.language == "en":
        return _template_en(data)
    lines = [f"Bună ziua{', ' + data.contact_name if data.contact_name else ''},", "",
             f"Vă scriu în legătură cu concertul {data.artist} din {ddmmyyyy(data.concert_date)}, de la {data.venue}. "
             "Am comparat rider-ul tehnic al trupei cu fișa sălii și avem nevoie de câteva confirmări."]
    if not data.has_sheet:
        lines += ["", "Nu avem fișa tehnică a sălii: vă rugăm să ne-o trimiteți, ca să putem verifica rider-ul."]
    if data.red:
        lines += ["", "Ce ne lipsește:"] + [_line(c) for c in data.red]
    if data.yellow:
        lines += ["", "Ce trebuie confirmat:"] + [_line(c) for c in data.yellow]
    if data.band:
        lines += ["", "Ce aduce trupa: " + ", ".join(c["label"] for c in data.band) + "."]
    if not data.red and not data.yellow:
        lines += ["", "Din fișa sălii, totul pare în regulă."]
    lines += ["", f"Vă rugăm să ne confirmați până la {ddmmyyyy(data.deadline)}.", "", "Mulțumesc,",
              data.tour_manager or "Tour managerul", f"Tour manager, {data.artist}"]
    return "\n".join(lines)


def _template_en(data: EmailInput) -> str:
    lines = [f"Hello{' ' + data.contact_name if data.contact_name else ''},", "",
             f"I am writing about the {data.artist} show on {ddmmyyyy(data.concert_date)} at {data.venue}. "
             "We compared the band's technical rider with the venue sheet and need a few confirmations."]
    if not data.has_sheet:
        lines += ["", "We do not have the venue's technical sheet: please send it so we can check the rider."]
    if data.red:
        lines += ["", "What we are missing:"] + [_line(c) for c in data.red]
    if data.yellow:
        lines += ["", "To confirm:"] + [_line(c) for c in data.yellow]
    if data.band:
        lines += ["", "The band brings: " + ", ".join(c["label"] for c in data.band) + "."]
    lines += ["", f"Please confirm by {ddmmyyyy(data.deadline)}.", "", "Thank you,",
              data.tour_manager or "Tour manager", f"Tour manager, {data.artist}"]
    return "\n".join(lines)


def build_prompt(data: EmailInput) -> str:
    facts = {
        "artist": data.artist, "venue": data.venue, "city": data.city, "concert_date": ddmmyyyy(data.concert_date),
        "deadline": ddmmyyyy(data.deadline), "venue_contact": data.contact_name, "tour_manager": data.tour_manager,
        "venue_sheet": "lipsește" if not data.has_sheet else "există",
        "missing_red": [{k: c[k] for k in ("label", "qty", "reason", "venue_value")} for c in data.red],
        "to_confirm_yellow": [{k: c[k] for k in ("label", "qty", "reason", "venue_value")} for c in data.yellow],
        "band_brings": [c["label"] for c in data.band],
    }
    language = "română" if data.language == "ro" else "engleză" if data.language == "en" else data.language
    return (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8").format(
        language=language, deadline=ddmmyyyy(data.deadline), facts_json=json.dumps(facts, ensure_ascii=False, indent=1))


def write(data: EmailInput, llm: LLMClient | None) -> Email:
    subj = subject(data)
    if llm is None:
        return Email(subj, template(data), TEMPLATE)
    outcome = retry_then_fallback(
        lambda _feedback: llm.complete_json(build_prompt(data), SCHEMA, prompt_version=PROMPT_VERSION),
        lambda answer: missing_elements(answer["body"], data),
        lambda: {"body": template(data)}, retries=0, event="rider_email")
    missing = outcome.errors[-1] if outcome.errors else []
    return Email(subj, outcome.value["body"].strip(), "llm" if outcome.from_llm else TEMPLATE, outcome.attempts, missing)


# --------------------------------------------------------------------------------------------- the job (DB)
def load_input(conn, audit_id: str, requested_by: str | None = None) -> tuple[EmailInput, str | None]:
    """The email's facts from the stored audit; also returns `to_email` (`venues.production_contact_email`)."""
    (tour_id, artist, city, venue, day, language, contact, to_email, has_sheet) = conn.execute(
        "SELECT t.id, t.artist_name, v.city, v.name, c.date, v.language, v.production_contact_name,"
        " v.production_contact_email, (v.stage_width_m IS NOT NULL OR v.power_32a_circuits IS NOT NULL"
        "  OR EXISTS (SELECT 1 FROM venue_equipment e WHERE e.venue_id = v.id))"
        " FROM rider_audits a JOIN concerts c ON c.id = a.concert_id JOIN tours t ON t.id = c.tour_id"
        " JOIN venues v ON v.id = a.venue_id WHERE a.id = %s", (audit_id,)).fetchone()
    tm = None
    if requested_by:
        tm = conn.execute("SELECT name FROM users WHERE id = %s", (requested_by,)).fetchone()
    if tm is None:  # the first tour manager of the tour
        tm = conn.execute("SELECT u.name FROM tour_members m JOIN users u ON u.id = m.user_id"
                          " WHERE m.tour_id = %s AND m.role = 'tour_manager' ORDER BY m.created_at LIMIT 1",
                          (tour_id,)).fetchone()
    rows = conn.execute(
        "SELECT k.requirement_label, k.status, k.reason, k.venue_value, i.item_normalized, i.qty, i.brought_by_band"
        " FROM rider_checks k LEFT JOIN rider_items i ON i.id = k.rider_item_id WHERE k.audit_id = %s"
        " ORDER BY i.source_page NULLS LAST, i.category, k.requirement_label", (audit_id,)).fetchall()
    data = EmailInput(artist, city, venue, day, language or "ro", contact, tm[0] if tm else None, has_sheet)
    for label, status, reason, venue_value, key, qty, band in rows:
        c = {"label": label, "reason": reason, "venue_value": venue_value, "item_normalized": key or squash(label),
             "qty": qty or 1}
        if band:
            data.band.append(c)
        elif status in ("red", "yellow"):
            getattr(data, status).append(c)
    return data, to_email


def create(conn, audit_id: str, llm: LLMClient | None, requested_by: str | None = None) -> str:
    """Writes the draft of the audit's email into `rider_emails` (one per audit: a new audit, a new email)."""
    data, to_email = load_input(conn, audit_id, requested_by)
    email = write(data, llm)
    return str(conn.execute(
        "INSERT INTO rider_emails (audit_id, to_email, subject, body) VALUES (%s, %s, %s, %s) RETURNING id",
        (audit_id, to_email, email.subject, email.body)).fetchone()[0])
