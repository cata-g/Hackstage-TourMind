"""The fixed summary (20 §6): written only from the report JSON, so every number in it exists there.

Used when there is no LLM and as the last fallback of the LLM summary (#33)."""
from __future__ import annotations

NO_MATERIAL = "Nu există materiale de la public pentru acest concert."
NOT_ENOUGH = "Datele nu ajung pentru o comparație între piese."

SECTION_RO = {"chorus": "refrenul", "verse": "strofa", "intro": "introducerea", "outro": "finalul",
              "bridge": "puntea", "break": "pauza", "inst": "partea instrumentală", "solo": "solo-ul",
              "start": "începutul", "end": "finalul"}


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_dec(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def fmt_pct(x: float) -> str:
    return f"{x:g}".replace(".", ",") + "%"


def count(n: int, noun: str) -> str:
    """Romanian puts „de” between a number and its noun from 20 on (20 de clipuri, 101 clipuri, 1.200 de bilete)."""
    return f"{fmt_int(n)} de {noun}" if n >= 20 and (n % 100 == 0 or n % 100 >= 20) else f"{fmt_int(n)} {noun}"


def _with_mean(title: str, means: dict) -> str:
    return f"{title} ({fmt_dec(means[title])})" if means.get(title) is not None else title


def moment_phrase(moment: dict) -> str:
    section = SECTION_RO.get(moment.get("section") or "")
    return f"{section} piesei «{moment['song']}»" if section else f"piesa «{moment['song']}»"


def template_summary(report: dict) -> str:
    concert, kpis = report["concert"], report["kpis"]
    means = {s["title"]: s["mean"] for s in report["songs"]}
    parts = [f"{concert['venue']}, {concert['city']}"
             + (f": {count(kpis['tickets_sold'], 'bilete vândute')} din {fmt_int(kpis['capacity'])} de locuri."
                if kpis["tickets_sold"] is not None else ".")]
    if not (kpis["participants"] or kpis["clips"] or kpis["photos"]):
        parts.append(NO_MATERIAL)
    else:
        share = f" ({fmt_pct(kpis['participants_pct'])} din spectatori)" if kpis["participants_pct"] is not None else ""
        parts.append(f"Tour Memory: {count(kpis['participants'], 'participanți')}{share}, "
                     f"{count(kpis['clips'], 'clipuri')} și {count(kpis['photos'], 'poze')}.")
        if report["moment_of_night"]:
            m = report["moment_of_night"]
            parts.append(f"Momentul serii: {moment_phrase(m)}, cu reacția {fmt_dec(m['reaction'])}.")
        if report["top"]:
            parts.append("Cele mai bune piese: " + ", ".join(_with_mean(t, means) for t in report["top"]) + ".")
            if report["weakest"]:
                weak = " și ".join(_with_mean(t, means) for t in report["weakest"])
                parts.append(f"Cele mai slabe: {weak}" + (", cântate una după alta." if report["weakest_consecutive"]
                                                          else "."))
        else:
            parts.append(NOT_ENOUGH)
    if report["issues"]:
        parts.append("Probleme tehnice: " + "; ".join(f"{i['time']}, {i['text']}" for i in report["issues"]) + ".")
    if report["weakest_consecutive"]:
        parts.append(f"Recomandare: separați în setlist piesele {report['weakest'][0]} și {report['weakest'][1]}.")
    elif report["weakest"]:
        parts.append(f"Recomandare: revedeți locul piesei {report['weakest'][0]} în setlist.")
    return " ".join(parts)
