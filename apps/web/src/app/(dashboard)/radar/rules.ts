// The 6 setlist rules of 23 §8, the same as tourmind_common.setlist_rules (the server checks them again).
// While the tour manager drags songs they are warnings only: the decision is theirs.
import type { PlannedSong } from "./types";

export const MAX_MOVED = 4;

export interface RuleWarning {
  rule: number;
  message: string;
}

export function checkRules(planned: PlannedSong[], proposed: string[]): RuleWarning[] {
  const info = new Map(planned.map((s) => [s.ref, s]));
  const plannedRefs = planned.map((s) => s.ref);
  const out: RuleWarning[] = [];

  const sameSongs = proposed.length === plannedRefs.length && new Set(proposed).size === proposed.length
    && plannedRefs.every((r) => proposed.includes(r));
  if (!sameSongs) return [{ rule: 1, message: "Aceleași piese, doar în altă ordine." }];

  const encore = planned.filter((s) => s.is_encore).map((s) => s.ref);
  if (encore.length && proposed.slice(-encore.length).join() !== encore.join()) {
    out.push({ rule: 2, message: "Piesele de bis rămân la final, în aceeași ordine." });
  }
  if (proposed[0] !== plannedRefs[0]) {
    out.push({ rule: 3, message: `Piesa de deschidere (${info.get(plannedRefs[0])?.title}) rămâne prima.` });
  }
  for (let i = 0; i + 2 < proposed.length; i++) {
    const trio = proposed.slice(i, i + 3);
    if (trio.every((r) => info.get(r)?.tempo === "slow")) {
      out.push({ rule: 4, message: `Trei piese lente una după alta: ${trio.map((r) => info.get(r)?.title).join(", ")}.` });
      break;
    }
  }
  const moved = proposed.filter((r, i) => plannedRefs[i] !== r);
  if (moved.length > MAX_MOVED) {
    out.push({ rule: 5, message: `Se mută ${moved.length} piese; cel mult ${MAX_MOVED} își pot schimba poziția.` });
  }
  const noData = moved.filter((r) => info.get(r)?.score == null);
  if (noData.length) {
    out.push({ rule: 6, message: `Piese fără date mutate: ${noData.map((r) => info.get(r)?.title).join(", ")}.` });
  }
  return out;
}

/** `changes` for an order, keeping the reasons that still match (contracts/json/setlist_proposal.schema.json). */
export function changesFor(previous: string[], order: string[], reasons: Map<string, string>, fallback: string) {
  return order.flatMap((ref, i) => {
    const from = previous.indexOf(ref) + 1;
    return from === i + 1 ? [] : [{ song: ref, from, to: i + 1, reason: reasons.get(`${ref}:${from}:${i + 1}`) ?? fallback }];
  });
}
