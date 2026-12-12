# TourMind · Date de test · D04 · Reacțiile, cifrele și problemele de la Cluj

| | |
|---|---|
| **Responsabil** | N1 (fișierele) · T1 (generatorul din seed) |
| **Fișiere** | `seed/reactions_ecou-cluj.json`, `seed/issues_ecou-cluj.json` |
| **Teste** | [T02](../teste/T02-date-comune.md), [T20](../teste/T20-show-report.md), [T23](../teste/T23-tour-radar.md) |

Clujul e un concert demonstrativ: nu are clipuri sau poze, doar reacțiile, cifrele și problemele de mai jos. Valorile au fost calculate cu un script și verificate; testele le folosesc ca rezultate așteptate.

## 1. Cronologia concertului și reacția pe piese

Pauzele dintre piese sunt de 60–135 s, iar pauza dinaintea bisului de 240 s. Concertul se termină la `concert_t = 4775` (79 min 35 s, adică 22:19:35).

| Poz. | `ref` | `start_t` | `end_t` | `mean` | `peak` | `t_peak` | `n_users` | `n_clips` | `b` (calculat) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `inceput` | 15 | 265 | 0,52 | 0,66 | 140 | 14 | 18 | 0,4810 |
| 2 | `drumul` | 340 | 565 | 0,61 | 0,74 | 450 | 16 | 21 | 0,5688 |
| 3 | `neon` | 650 | 860 | 0,74 | 0,85 | 740 | 22 | 29 | 0,7021 |
| 4 | `ploaie` | 970 | 1230 | 0,38 | 0,52 | 1130 | 8 | 10 | 0,3414 |
| 5 | `fara-harta` | 1300 | 1535 | 0,57 | 0,70 | 1410 | 15 | 19 | 0,5283 |
| 6 | `scrisoare` | 1655 | 1935 | 0,33 | 0,45 | 1820 | 6 | 7 | 0,2947 |
| 7 | `liniste` | 1995 | 2240 | 0,29 | 0,41 | 2150 | 3 | 4 | 0,2481 |
| 8 | `foc` | 2335 | 2535 | 0,81 | 0,92 | 2430 | 27 | 38 | 0,7669 |
| 9 | `ecou` | 2670 | 2940 | 0,88 | 0,96 | 2710 | 33 | 46 | 0,8589 |
| 10 | `oras` | 3030 | 3260 | 0,66 | 0,79 | 3140 | 19 | 25 | 0,6207 |
| 11 | `valuri` | 3340 | 3580 | 0,59 | 0,72 | 3460 | 14 | 18 | 0,5521 |
| 12 | `doi` | 3680 | 3895 | 0,71 | 0,83 | 3790 | 21 | 28 | 0,6664 |
| 13 | `ultimul-tren` | 3980 | 4235 | 0,64 | 0,77 | 4120 | 17 | 22 | 0,6042 |
| 14 | `acasa` | 4475 | 4775 | 0,90 | 0,95 | 4680 | 30 | 41 | 0,8884 |

`mean` sunt valorile din studiul de caz. Nicio piesă nu are `insufficient = true`: media serii se calculează din toate cele 14, ca în studiul de caz. Liniște are doar 4 clipuri (banda de încredere lată), iar Ecou și Acasă peste 25 fiecare.

## 2. Formatul fișierelor

`seed/reactions_ecou-cluj.json`:

```json
{ "concert": "ecou-cluj",
  "kpis": { "participants": 186, "clips": 412, "photos": 960, "clips_placed": 389 },
  "songs": [ { "song": "inceput", "position": 1, "start_t": 15, "end_t": 265, "mean": 0.52, "peak": 0.66,
               "t_peak": 140, "n_users": 14, "n_clips": 18 } ] }
```

`seed/issues_ecou-cluj.json`:

```json
[ { "time": "15:40", "severity": "major", "text": "Al treilea circuit de 32 A adus de sală abia la 15:40" },
  { "time": "16:42", "severity": "minor", "text": "Monitorul 3 a pocnit la soundcheck, schimbat" } ]
```

`kpis` intră în `concerts.demo_stats`. `start_t` și `end_t` intră în `setlist_performed` (`source = 'seed'`).

## 3. Cum se generează curba (`reaction_timeline`)

Generatorul din seed e determinist:

1. Ferestrele: `t = 0, 10, …, 4770` (478 de ferestre). O fereastră aparține unei piese dacă `start_t ≤ t < end_t`.
2. În ferestrele piesei: `n_sources = max(1, round(n_users × f))`, cu `f = 0,6` la cel mult 20 s de `t_peak` și `0,35` în rest (rotunjire la cel mai apropiat întreg, .5 în sus).
3. Reacția: `reaction = b + (peak − b) × max(0, 1 − |t − t_peak| / 40)`, rotunjită la 3 zecimale. `b` se calculează pentru fiecare piesă ca media ponderată cu `n_sources` să fie exact `mean`: `b = (mean − peak × K) / (1 − K)`, unde `K` e media ponderată cu `n_sources` a factorului `max(0, 1 − |t − t_peak| / 40)` pe ferestrele piesei. Coloana `b` din §1 are valorile rezultate.
4. Aplauzele: ferestrele din afara pieselor care încep la mai puțin de 30 s după sfârșitul unei piese (`0 ≤ t − end_t < 30`) au `n_sources = 1` și `reaction = 0,30`. Inegalitatea e strictă: o fereastră care începe exact la 30 s după piesă nu mai e aplauze (altfel ar ieși 388 de ferestre cu surse, nu 382).
5. Restul ferestrelor: `n_sources = 0`, `reaction = null`.
6. `confidence`: `high` ≥ 5 · `medium` 3–4 · `low` 1–2 · `none` 0. `song_id` e completat doar în ferestrele pieselor. `volume`, `singing`, `density` și `motion` rămân `null`.

## 4. Valorile de control

| Ce | Valoare |
|---|---|
| Ferestre | 478 (`t` de la 0 la 4770) |
| Ferestre cu cel puțin o sursă | 382 → **acoperire 79,9%** |
| Încredere | `high` 270 · `medium` 26 · `low` 86 · `none` 96 |
| Maximul curbei | 0,96 la `t = 2710`, unic |
| Primele 3 vârfuri (`n_sources ≥ 3`, la cel puțin 60 s distanță) | Ecou `t = 2710` (0,96; 20 de surse) · Acasă `t = 4680` (0,95; 18) · Foc `t = 2430` (0,92; 16) |
| Pe fiecare piesă | media ponderată cu `n_sources` = `mean` (± 0,005); maximul = `peak`, la `t_peak` |
| Media serii | 0,6164, afișată 0,62 |
| Momentul serii | Ecou, fereastra 2710; mijlocul ei (2715) e la 45 s în piesă, în primul refren (41,2–70,1 s în `ecou.sections.json`) → „refrenul piesei «Ecou», minutul 45” |
| Segmentele curbei | 14 segmente continue; golurile încep la `t` = 0, 300, 600, 890, 1260, 1570, 1970, 2270, 2570, 2970, 3290, 3610, 3930, 4270 |

## 5. Diferențe față de studiul de caz

Studiul de caz spune că setlistul durează „aproximativ 1 oră și 52 de minute” și pune un clip al Anei în „Acasă” la `concert_t = 6481`. Duratele pieselor însumează însă 56 min 55 s, deci cronologia din seed (79 min 35 s, cu pauze) e cea realistă și e **sursa de adevăr pentru teste**. Celelalte momente din studiul de caz se potrivesc: clipul Anei din Neon (732,6) cade în Neon, iar cel din Ecou (2712,4) cade în Ecou. Clipurile Anei nu fac parte din seed-ul Clujului, care nu are materiale.
