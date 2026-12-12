"""Rider extraction (21 §5.1, #35): PDF → requirements → channel check → normalized, merged `rider_items`.

1. pdfplumber, page by page: `extract_tables()` with the line strategy, then the text strategy when a page has no
   ruled table (kept only when it looks like a table); the text outside the tables, with its page.
2. Under 200 characters of text in the whole document → `scanned_pdf`, nothing is extracted.
3. The LLM turns tables and text into requirements (`rider_requirements.schema.json`). An answer that breaks the
   schema or the channel check gets one retry with the errors; then (or straight away, with no LLM) the rule-based
   parser of the input list, the other tables and the usual rider phrases (00 §6 principle 4).
4. The channel check: the channels of the requirements must be exactly 1…N of the input list table.
5. `normalize` + merge on (category, item_normalized): quantities add up, channels are joined.
"""
from __future__ import annotations

import io
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from llm import LLMClient, retry_then_fallback

from rider.normalize import contracts_dir, normalize, squash

PROMPT_VERSION = "rider_v1"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MIN_TEXT_CHARS = 200
SCANNED = "scanned_pdf"
INVALID = "invalid_pdf"
MESSAGES = {
    SCANNED: "Rider-ul pare scanat. Pentru moment funcționează doar PDF-uri generate din calculator.",
    INVALID: "Fișierul nu poate fi citit ca PDF.",
}
NO_CHANNEL_TABLE = "Nu am găsit un tabel de canale: cerințele vin din text."
# 21 §4: listed, but not compared (foh and lighting until RID-13)
NOT_CHECKED = frozenset({"hospitality", "other", "foh", "lighting"})
_DASHES = re.compile(r"[‐-―−]")
_BAND = re.compile(r"band\s+suppl|supplied\s+by\s+(?:the\s+)?band|adus\w*\s+de\s+trup|aduce\s+trupa|own\b", re.I)
_CHANNEL_HEADERS = {"ch", "chan", "channel", "channels", "canal", "canale", "input", "inputs", "in"}


@dataclass
class Table:
    page: int
    rows: list[list[str]]

    @property
    def header(self) -> list[str]:
        return [squash(c) for c in self.rows[0]] if self.rows else []

    def column(self, *names: str, prefix: bool = False) -> int | None:
        for i, h in enumerate(self.header):
            if h in names or (prefix and any(h.startswith(n) for n in names)):
                return i
        return None


@dataclass
class PdfContent:
    pages: int
    chars: int
    tables: list[Table]
    texts: list[tuple[int, str]]  # (page, text outside the tables)


@dataclass
class Extraction:
    status: str  # done | failed
    items: list[dict] = field(default_factory=list)  # merged rider_items
    extraction: dict | None = None
    error: str | None = None


# ---------------------------------------------------------------------------------------------------- 1. the PDF
def _clean(cell) -> str:
    return " ".join(str(cell or "").split())


def _looks_like_table(rows: list[list[str]]) -> bool:
    """The text strategy finds a 'table' in any paragraph: keep only a header with a column we know."""
    if len(rows) < 3 or len(rows[0]) < 2:
        return False
    header = {squash(c) for c in rows[0]}
    return bool(header & (_CHANNEL_HEADERS | {"item", "qty", "quantity", "source", "mic", "micdi", "element"}))


def read_pdf(data: bytes) -> PdfContent:
    tables: list[Table] = []
    texts: list[tuple[int, str]] = []
    chars = 0
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for n, page in enumerate(pdf.pages, start=1):
            chars += len((page.extract_text() or "").strip())
            found = page.find_tables()
            if not found:
                found = [t for t in page.find_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
                         if _looks_like_table([[_clean(c) for c in r] for r in t.extract()])]
            boxes = [t.bbox for t in found]
            for t in found:
                rows = [[_clean(c) for c in row] for row in t.extract()]
                rows = [r for r in rows if any(r)]
                if rows:
                    tables.append(Table(n, rows))

            def outside(obj, boxes=boxes):
                return not any(b[0] <= obj.get("x0", 0) and obj.get("x1", 0) <= b[2] and
                               b[1] <= obj.get("top", 0) and obj.get("bottom", 0) <= b[3] for b in boxes)
            text = (page.filter(outside).extract_text() if boxes else page.extract_text()) or ""
            if text.strip():
                texts.append((n, text.strip()))
        return PdfContent(pages=len(pdf.pages), chars=chars, tables=tables, texts=texts)


# ---------------------------------------------------------------------------------------- 4. the channel check
def channel_numbers(text: str | None) -> list[int]:
    """'8-10, 15-16' → [8, 9, 10, 15, 16]; '4–5' → [4, 5]; duplicates are kept."""
    out: list[int] = []
    for part in _DASHES.sub("-", text or "").replace(";", ",").split(","):
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            out += list(range(a, b + 1)) if b >= a else [a]
    return out


def compact_channels(numbers: list[int]) -> str | None:
    """[8, 9, 10, 15, 16] → '8-10, 15-16'."""
    runs: list[list[int]] = []
    for n in sorted(set(numbers)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in runs) or None


def input_list(tables: list[Table]) -> Table | None:
    for t in tables:
        if t.column(*_CHANNEL_HEADERS) is not None:
            return t
    return None


def _ro_list(numbers) -> str:
    return ", ".join(str(n) for n in numbers)


def channel_check(requirements: list[dict], table: Table | None) -> dict:
    """21 §5.1 step 4: the channels of the requirements are exactly 1…N of the input list, once each."""
    if table is None:
        return {"ok": False, "message": NO_CHANNEL_TABLE, "table_page": None,
                "channels": {"expected": [], "missing": [], "duplicated": [], "unknown": []}}
    col = table.column(*_CHANNEL_HEADERS)
    listed = [n for row in table.rows[1:] for n in channel_numbers(row[col])]
    last = max(listed, default=0)
    expected = list(range(1, last + 1))
    covered = Counter(n for r in requirements for n in channel_numbers(r.get("channel")))
    missing = [n for n in expected if n not in covered]
    duplicated = sorted(n for n, k in covered.items() if k > 1)
    unknown = sorted(n for n in covered if n not in expected)
    problems = []
    if missing:
        problems.append(f"lipsește canalul {missing[0]}" if len(missing) == 1 else f"lipsesc canalele {_ro_list(missing)}")
    if duplicated:
        problems.append(f"canalul {duplicated[0]} apare de mai multe ori" if len(duplicated) == 1
                        else f"canalele {_ro_list(duplicated)} apar de mai multe ori")
    if unknown:
        problems.append(f"canalul {unknown[0]} nu e în tabel" if len(unknown) == 1
                        else f"canalele {_ro_list(unknown)} nu sunt în tabel")
    if problems:
        message = f"Atenție, în tabelul de canale de pe pagina {table.page}: " + "; ".join(problems) + "."
    else:
        message = f"Am extras canalele 1–{last} din tabelul de pe pagina {table.page}"
    return {"ok": not problems, "message": message, "table_page": table.page,
            "channels": {"expected": expected, "missing": missing, "duplicated": duplicated, "unknown": unknown}}


# ---------------------------------------------------------------------------------- 3a. the LLM structuring
def requirements_schema() -> dict:
    return json.loads((contracts_dir() / "json" / "rider_requirements.schema.json").read_text(encoding="utf-8"))


def build_prompt(content: PdfContent, errors: list[str] | None = None) -> str:
    tables = [{"page": t.page, "rows": t.rows} for t in content.tables]
    texts = [{"page": p, "text": t} for p, t in content.texts]
    prompt = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8").format(
        pages=content.pages, tables_json=json.dumps(tables, ensure_ascii=False, indent=1),
        texts_json=json.dumps(texts, ensure_ascii=False, indent=1))
    if errors:
        prompt += "\n\nRăspunsul anterior a fost respins de verificare. Corectează:\n" + "\n".join(f"- {e}" for e in errors)
    return prompt


def validate_requirements(answer: dict, content: PdfContent) -> list[str]:
    """The domain checks on top of the schema (the client validates the schema)."""
    reqs = answer.get("requirements") or []
    errors = []
    if not reqs:
        errors.append("lista de cerințe e goală")
    for r in reqs:
        if not 1 <= r.get("source_page", 0) <= content.pages:
            errors.append(f"„{r.get('item')}”: source_page {r.get('source_page')} nu există (documentul are {content.pages} pagini)")
        if r.get("category") in ("stage", "riser") and not r.get("spec"):
            errors.append(f"„{r.get('item')}”: lipsesc dimensiunile minime (spec)")
    check = channel_check(reqs, input_list(content.tables))
    if input_list(content.tables) is not None and not check["ok"]:
        errors.append(check["message"])
    return errors


# ------------------------------------------------------------------------------ 3b. the rule-based variant
_COUNT = re.compile(r"^\s*(\d+)\s*(?:[x×]|pcs?\.?|buc\.?)\s*(.+)$", re.I)
_RANGE = re.compile(r"(\d+)\s*-\s*(\d+)")


def _qty(text: str) -> tuple[int | None, str | None]:
    """'2' → 2; '2–3' → 3 with the range noted (21 §10)."""
    text = _DASHES.sub("-", text or "")
    if m := _RANGE.search(text):
        return max(int(m.group(1)), int(m.group(2))), f"interval {m.group(1)}–{m.group(2)}"
    if m := re.search(r"\d+", text):
        return int(m.group(0)), None
    return None, None


def _is_di(name: str) -> bool:
    key = normalize(name)
    return key in ("diactiv", "dipasiv") or bool(re.search(r"\bdi\b", name, re.I))


def _input_list_rows(table: Table) -> list[dict]:
    ch = table.column(*_CHANNEL_HEADERS)
    mic = table.column("mic", "micdi", "microphone", "micordi", "midi", "di", "mic/di", prefix=True)
    notes = table.column("notes", "note", "comments", "obs", "observatii", prefix=True)
    out = []
    for row in table.rows[1:]:
        channels = channel_numbers(row[ch]) if ch is not None else []
        cell = row[mic] if mic is not None else ""
        if not cell or not channels:
            continue
        m = _COUNT.match(cell)
        qty, name = (int(m.group(1)), m.group(2).strip()) if m else (len(channels), cell)
        note = row[notes] if notes is not None else ""
        band = bool(_BAND.search(note))
        rest = None if band or not note else note
        out.append({"category": "di" if _is_di(name) else "mic", "item": name, "qty": qty,
                    "channel": compact_channels(channels), "notes": rest, "brought_by_band": band,
                    "source_page": table.page, "spec": None,
                    "_raw": " | ".join(c for c in row if c)})
    return out


def _item_table_rows(table: Table, page_text: str) -> list[dict]:
    item = table.column("item", "element", "equipment", "description", "descriere", prefix=True)
    qty = table.column("qty", "quantity", "cant", "cantitate", "pcs", prefix=True)
    if item is None:
        return []
    backline = "backline" in page_text.lower() or "backline" in " ".join(table.rows[0]).lower()
    band = bool(_BAND.search(page_text)) and backline
    out = []
    for row in table.rows[1:]:
        if not row[item]:
            continue
        q, rng = _qty(row[qty]) if qty is not None else (1, None)
        out.append({"category": "backline" if backline else "other", "item": row[item], "qty": q or 1,
                    "channel": None, "notes": rng, "brought_by_band": band, "source_page": table.page,
                    "spec": None, "_raw": " | ".join(c for c in row if c)})
    return out


_NUM = r"(\d+(?:[.,]\d+)?)"
_Q = r"(\d+(?:\s*-\s*\d+)?)\s*"
# a quantity is "5 × wedge", "5 x wedge", "5 wedges" or "5 wedge monitors", never a label such as "Wedge 4"
_TEXT_RULES = [  # (pattern, category, item); the first group is the quantity; item None = from the match
    (re.compile(r"(\d+)\s+(?:spare\s+|extra\s+|de\s+rezerv\w+\s+)?(active|passive)\s+di\b", re.I), "di", None),
    (re.compile(_Q + r"(?:[x×]\s*wedge(?:\s+monitors?)?|wedges\b|wedge\s+monitors?)", re.I), "monitor", "wedge"),
    (re.compile(_Q + r"(?:[x×]\s*side\s*-?\s*fills?|side\s*-?\s*fills\b)", re.I), "monitor", "sidefill"),
    (re.compile(_Q + r"(?:[x×]\s*drum\s*-?\s*fills?|drum\s*-?\s*fills\b)", re.I), "monitor", "drum fill"),
    (re.compile(r"(\d+)\s*[x×]\s*32\s*a\s*cee", re.I), "power", "32A CEE"),
]
_STAGE = re.compile(r"\bstage\s*:\s*(?:min\.?|minimum)?\s*" + _NUM + r"\s*m?\s*[x×]\s*" + _NUM + r"\s*m", re.I)
_RISER = re.compile(r"\b(?:drum\s+)?riser\s*:\s*(?:min\.?|minimum)?\s*" + _NUM + r"\s*m?\s*[x×]\s*" + _NUM + r"\s*m", re.I)
_IEM = re.compile(r"\bin-?\s*ear\b|\bIEM\b", re.I)
_SIDE = re.compile(r"\bon\s+(stage\s+(?:left|right))", re.I)


def _sentences(text: str) -> list[str]:
    flat = " ".join(_DASHES.sub("-", text).split())
    # split before a capital letter only: "min. 10m x 6m" stays one sentence
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z«„\"])", flat) if s.strip()]


def _num(s: str) -> float:
    v = float(s.replace(",", "."))
    return int(v) if v.is_integer() else v


def _text_rows(page: int, text: str) -> list[dict]:
    out = []
    for part in _sentences(text):
        band = bool(_BAND.search(part))
        for pattern, category, item in _TEXT_RULES:
            for m in pattern.finditer(part):
                qty, notes = _qty(m.group(1))
                if category == "di" and re.search(r"spare|extra|rezerv", m.group(0), re.I):
                    notes = "spare"
                if category == "power" and (side := _SIDE.search(part)):
                    notes = side.group(1).lower()
                out.append({"category": category, "item": item or f"{m.group(2).capitalize()} DI", "qty": qty,
                            "channel": None, "notes": notes, "brought_by_band": band, "source_page": page,
                            "spec": None, "_raw": part})
        for pattern, category, item in ((_STAGE, "stage", "Stage"), (_RISER, "riser", "Drum riser")):
            if m := pattern.search(part):
                out.append({"category": category, "item": item, "qty": 1, "channel": None, "notes": None,
                            "brought_by_band": False, "source_page": page, "_raw": part,
                            "spec": {"min_w_m": _num(m.group(1)), "min_d_m": _num(m.group(2))}})
        if _IEM.search(part):
            m = re.search(r"(\d+)\s*[x×]\s*in-?\s*ear", part, re.I)
            out.append({"category": "iem", "item": "In-ear system", "qty": int(m.group(1)) if m else 1,
                        "channel": None, "notes": None, "brought_by_band": band, "source_page": page,
                        "spec": None, "_raw": part})
    return out


def rule_requirements(content: PdfContent) -> list[dict]:
    """The rule-based variant: the input list rows, the other item tables, then the usual rider phrases."""
    reqs: list[dict] = []
    channels_table = input_list(content.tables)
    page_text = {p: t for p, t in content.texts}
    for t in content.tables:
        reqs += _input_list_rows(t) if t is channels_table else _item_table_rows(t, page_text.get(t.page, ""))
    for page, text in content.texts:
        reqs += _text_rows(page, text)
    return reqs


# ----------------------------------------------------------------------------------------- 5. merge and run
def merge(requirements: list[dict]) -> list[dict]:
    """21 §5.1 step 6: one item per (category, item_normalized); quantities add up, channels are joined."""
    merged: dict[tuple[str, str], dict] = {}
    for r in requirements:
        key = (r["category"], normalize(r["item"]))
        raw = r.get("_raw") or r["item"]
        if key not in merged:
            merged[key] = {"category": r["category"], "item": r["item"], "item_normalized": key[1], "qty": 0,
                           "_channels": [], "spec": r.get("spec"), "brought_by_band": True, "_notes": [],
                           "source_page": r["source_page"], "_raw": []}
        m = merged[key]
        m["qty"] += int(r["qty"])
        m["_channels"] += channel_numbers(r.get("channel"))
        m["spec"] = m["spec"] or r.get("spec")
        m["brought_by_band"] = m["brought_by_band"] and bool(r.get("brought_by_band"))
        if r.get("notes") and r["notes"] not in m["_notes"]:
            m["_notes"].append(r["notes"])
        m["source_page"] = min(m["source_page"], r["source_page"])
        m["_raw"].append(raw)
    out = []
    for m in merged.values():
        out.append({"category": m["category"], "item": m["item"], "item_normalized": m["item_normalized"],
                    "qty": m["qty"], "channel": compact_channels(m.pop("_channels")), "spec": m["spec"],
                    "brought_by_band": m["brought_by_band"], "notes": "; ".join(m["_notes"]) or None,
                    "source_page": m["source_page"], "raw_text": " / ".join(m["_raw"])})
    return out


def attach_rows(requirements: list[dict], content: PdfContent) -> list[dict]:
    """Keeps the input list row(s) of each requirement (`raw_text`): the stage plot finds the musician from them
    ("Lead vocal" → vox). The rule-based variant already has them; a model answer only has the channels."""
    table = input_list(content.tables)
    if table is None:
        return requirements
    col = table.column(*_CHANNEL_HEADERS)
    rows = [(set(channel_numbers(row[col])), " | ".join(c for c in row if c)) for row in table.rows[1:]]
    for r in requirements:
        wanted = set(channel_numbers(r.get("channel")))
        if wanted and not r.get("_raw"):
            r["_raw"] = " / ".join(text for chans, text in rows if chans & wanted) or None
    return requirements


def structure(content: PdfContent, llm: LLMClient | None):
    """The requirements and where they come from ('llm' or 'rules')."""
    fallback = lambda: {"requirements": rule_requirements(content)}  # noqa: E731
    if llm is None:
        return fallback()["requirements"], "rules"
    schema = requirements_schema()
    outcome = retry_then_fallback(
        lambda feedback: llm.complete_json(build_prompt(content, feedback), schema, prompt_version=PROMPT_VERSION),
        lambda answer: validate_requirements(answer, content), fallback, event="rider_extract")
    return attach_rows(outcome.value["requirements"], content), "llm" if outcome.from_llm else "rules"


def extract(data: bytes, llm: LLMClient | None) -> Extraction:
    try:
        content = read_pdf(data)
    except Exception:  # pdfminer raises many kinds of errors on a broken file
        return Extraction("failed", error=INVALID, extraction={"message": MESSAGES[INVALID]})
    if content.chars < MIN_TEXT_CHARS:
        return Extraction("failed", error=SCANNED, extraction={"message": MESSAGES[SCANNED], "chars": content.chars})
    requirements, source = structure(content, llm)
    check = channel_check(requirements, input_list(content.tables))
    items = merge(requirements)
    return Extraction("done", items=items, extraction={**check, "source": source, "requirements": len(items),
                                                      "pages": content.pages})


def save(conn, rider_id: str, result: Extraction) -> None:
    """Replaces the rider's items (a rerun of the job gives the same rows) and records the result."""
    from psycopg.types.json import Jsonb

    with conn.transaction():
        conn.execute("DELETE FROM rider_items WHERE rider_id = %s", (rider_id,))
        for it in result.items:
            conn.execute(
                "INSERT INTO rider_items (rider_id, category, item, item_normalized, qty, channel, spec, brought_by_band,"
                " notes, source_page, raw_text) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (rider_id, it["category"], it["item"], it["item_normalized"], it["qty"], it["channel"],
                 Jsonb(it["spec"]) if it["spec"] else None, it["brought_by_band"], it["notes"], it["source_page"],
                 it["raw_text"]))
        conn.execute("UPDATE riders SET status = %s, extraction = %s, error = %s WHERE id = %s",
                     (result.status, Jsonb(result.extraction), result.error, rider_id))
