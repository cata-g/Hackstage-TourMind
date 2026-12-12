"""The 6 setlist rules of 23 §8, shared by the worker (blocking for the LLM, #44) and the API
(warnings when the tour manager edits a proposal, #45)."""
from __future__ import annotations

from dataclasses import dataclass

MAX_MOVED = 4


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
