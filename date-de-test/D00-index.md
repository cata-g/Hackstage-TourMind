# TourMind · Date de test · D00 · Index

Ce conține `testdata/`, cine produce fiecare fișier, până la ce oră și ce teste îl folosesc. Conținutul exact e în D01–D05.

Fișierele se produc **la eveniment**: regulamentul HackStage cere ca munca la proiect să se facă în timpul lui. Documentele de față sunt doar specificația, ca N1 și N2 să știe exact ce să facă și ca testele să aibă rezultate așteptate fixe.

| | |
|---|---|
| **Responsabili** | N1 (date, documente, rider) · N2 (footage, asset-uri) · T1 (scriptul de seed și verificarea) |
| **Formate** | cele din [02 §5](../prd/02-date-comune.md) |
| **Verificare** | `make check-testdata` (DAT-05) și testele din [T02](../teste/T02-date-comune.md) |

## 1. Fișierele

| Fișier | Conținut | Cine | Până la | Specificație | Teste |
|---|---|---|---|---|---|
| `tour.json` | turneul, 16 piese, 5 concerte | N1 | ora 2 | [D01 §1](D01-turneu-sali-bilete.md) | T02, T10, T20, T23 |
| `venues/*.json` | 5 săli: echipament, zone, reguli, contact | N1 | ora 2 | [D01 §2](D01-turneu-sali-bilete.md) | T02, T21, T22, T23, T24 |
| `tickets/ticket_sales.csv`, `tickets/sales_curve.json` | vânzări zilnice pe zone; curba așteptată | N1 (cu scriptul din D01 §3) | ora 3 | [D01 §3](D01-turneu-sali-bilete.md) | T23 |
| `tickets/ticket_sales_2027-03-07.csv` | vânzările Brașovului din 1–7 martie (P1) | N1 | ora 14 | [D01 §3](D01-turneu-sali-bilete.md) | T23 |
| `budget/ecou-brasov.json` | liniile de buget | N1 | ora 6 | [D01 §4](D01-turneu-sali-bilete.md) | T23, T24 |
| `docs/rider_artistx_2027.pdf` | rider-ul de 6 pagini | N1 | ora 3 | [D02 §1](D02-rider-si-documente.md) | T21, T22 |
| `docs/rider_scanat.pdf` | același rider, tipărit și scanat | N1 | ora 6 | [D02 §1](D02-rider-si-documente.md) | T21 |
| `docs/fisa_{venue_ref}.pdf` | fișele celor 4 săli | N1 | ora 3 | [D02 §3](D02-rider-si-documente.md) | T21, T22 |
| `docs/raspuns_hala_somes.md` | răspunsul sălii la emailul din Rider Auditor | N1 | ora 4 | [D02 §5](D02-rider-si-documente.md) | T22 |
| `docs/contract_hala_somes.pdf` | contract demonstrativ, vizibil doar tour managerului | N1 | ora 4 | [D02 §6](D02-rider-si-documente.md) | T01, T22 |
| `expected/rider_items.json`, `expected/rider_{venue_ref}.json` | rezultatele așteptate ale Rider Auditor | N1 | ora 3 | [D02 §2, §4](D02-rider-si-documente.md) | T21 |
| `contracts/data/equipment_aliases.json`, `equipment_equivalents.json` | sinonime și echivalențe | N1 + T2 | ora 3 | [D02 §7](D02-rider-si-documente.md) | T21 |
| `daysheets/{concert_code}.json` | programul celor 4 zile de concert | N1 | ora 4 | [D03 §1](D03-crew-copilot.md) | T22 |
| `copilot_eval.json` | 15 întrebări cu răspunsul și sursa așteptate | N1 | ora 5 | [D03 §2](D03-crew-copilot.md) | T22 |
| `seed/reactions_ecou-cluj.json`, `seed/issues_ecou-cluj.json` | reacțiile, cifrele și problemele de la Cluj | N1 (valorile din D04) | ora 2 | [D04](D04-reactii-cluj.md) | T02, T20, T23 |
| `reference/*` | audio și secțiuni pentru piesele live; secțiunile piesei Ecou | N1 | ora 3 | [D05 §2](D05-concert-live-si-asseturi.md) | T10, T11, T20 |
| `footage/{persona}/*` | materialele concertului live, de la 6 persoane | N2 | ora 3 | [D05 §3](D05-concert-live-si-asseturi.md) | T01, T10, T11, T20 |
| `expected/offsets.json` | ofsetul real al fiecărui clip, notat manual | N1 | ora 6 | [D05 §4](D05-concert-live-si-asseturi.md) | T10 |
| `assets/*` | overlay, LUT, intro, cardul final, șablonul de poster | N2 | ora 6 | [D05 §5](D05-concert-live-si-asseturi.md) | T11 |
| `cities/{city}.md` | cardurile celor 4 orașe | N1 | doar dacă se face Tour Planner | [D05 §6](D05-concert-live-si-asseturi.md) | T23, T24 |

„Până la” e ora din hackathon la care fișierul trebuie să existe ca testele care îl folosesc să poată rula. Orele sunt o propunere, aliniată cu punctele de control din [planul de lucru](https://claude.ai/artifact/QRBzEWZK7DzFoZAJPQ2geD) (orele 2, 3, 14 și 20); se ajustează acolo.

## 2. Reguli pentru toate fișierele

- **Nume de fișiere și identificatori** (`ref`, `code`, `venue_ref`) fără diacritice, cu litere mici și cratimă: `ecou-cluj`, `hala-somes`, `fara-harta`. Textele afișate păstrează diacriticele.
- **Date** în format ISO (`2027-02-27`), **ore** locale (`21:00`), fusul `Europe/Bucharest`.
- **Codificare** UTF-8, fără BOM.
- **Persoane:** doar nume fictive („Mihai P.”), telefoane de forma `+40 7xx xxx xxx`, emailuri pe `exemplu.ro`. Excepție: footage-ul concertului live, cu acordul scris al celor filmați (D05 §1).
- **Muzică:** doar piese cu drepturi clarificate (piesele concertului live). Piesele lui Artist X sunt fictive și nu au audio.
- **Etichete:** tot ce ține de turneul „Ecou” are `data_label = "demonstrativ"`; concertul live are `"real"`.
- **O singură sursă pentru fiecare valoare:** dacă o cifră apare în mai multe fișiere (de exemplu capacitatea unei săli), toate o iau din același loc: fișa JSON a sălii.

## 3. Ce verifică `make check-testdata`

| Verificare | Valoare așteptată |
|---|---|
| Piese în `tour.json` | 16 (14 ale lui Artist X, 2 live); `ref` unic |
| Concerte | 5, cu codurile din [02 §6.3](../prd/02-date-comune.md) |
| Săli | 5; suma capacităților zonelor = `capacity_total` |
| Bilete cumulate la 2027-02-28 | Cluj 1.200, Iași 702, Brașov 400, Timișoara 392 (D01 §3) |
| Buget Brașov | suma liniilor = 75.000 RON |
| Rider | 24 de cerințe în `expected/rider_items.json`; canalele 1–16 acoperite |
| `copilot_eval.json` | 15 întrebări, dintre care 3 fără răspuns |
| Reacții Cluj | 14 piese; media serii 0,6164; curba generată respectă controalele din D04 §4 |
| Footage | 6 persoane; `fara-promo` cu `consent_promo = false`; toate pozele au `DateTimeOriginal`, în afară de cele marcate în D05 §3; toate clipurile au `creation_time` |
| Asset-uri | fișierele din D05 §5, cu dimensiunile cerute |
