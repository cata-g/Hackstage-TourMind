# TourMind · Teste · T02 · Date comune

| | |
|---|---|
| **PRD** | [02 · Date comune](../prd/02-date-comune.md) |
| **Responsabil** | T1 |
| **Date** | toate fișierele din [D00](../date-de-test/D00-index.md) |

## 1. Schema, seed-ul și MinIO

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-DAT-01 | DAT-01 | I | P0 | Pe o bază goală: migrațiile din `contracts/db/migrations/`; se compară tabelele și coloanele cu lista din [02 §3](../prd/02-date-comune.md) | toate cele 35 de tabele există, cu coloanele, `NOT NULL`-urile și `CHECK`-urile din §3; extensiile `vector` (pgvector) și `unaccent` sunt instalate |
| TC-DAT-02 | DAT-02 | I | P0 | `make seed` după `make reset`; se numără rândurile | 5 concerte, 16 piese, 5 săli, 8 zone, 5 conturi de demo, setlisturi (4 × 14 și 1 × 2), programul celor 4 zile, documentele din [D02](../date-de-test/D02-rider-si-documente.md) |
| TC-DAT-03 | DAT-02 | I | P0 | După seed: totalurile din `ticket_sales` pe concert și pe zonă, până la 2027-02-28 | exact valorile din [D01 §3.2](../date-de-test/D01-turneu-sali-bilete.md): Cluj 1.200, Iași 702, Brașov 400 (A 330, B 40, C 30), Timișoara 392 |
| TC-DAT-04 | DAT-02 | I | P0 | După seed: costurile și bugetul | Brașov `cost_total_ron = 75000`, `cost_source = 'manual'`; Iași 62.000; Timișoara și Cluj fără cost; suma liniilor din `budget_lines` pentru Brașov = 75.000 |
| TC-DAT-05 | DAT-02 | I | P0 | După seed: curba de la Cluj, comparată cu valorile de control din [D04 §4](../date-de-test/D04-reactii-cluj.md) | 478 de ferestre; maximul 0,96, unic, la `t = 2710`; pe fiecare piesă, media ponderată = `mean` ± 0,005; acoperire 79,9%; încredere `high` 270 · `medium` 26 · `low` 86 · `none` 96; `concerts.demo_stats` = 186 / 412 / 960 / 389 |
| TC-DAT-06 | DAT-02 | I | P0 | Se rulează `make seed` de două ori la rând | a doua rulare nu dublează nimic (numărătorile din TC-DAT-02 rămân aceleași) |
| TC-DAT-07 | DAT-03 | I | P0 | `docker-compose up` pe o mașină curată, apoi se listează bucket-urile MinIO | există `raw`, `derived`, `reference`, `documents`, `renders`, `assets`, toate private (o cerere anonimă dă 403) |
| TC-DAT-08 | DAT-04 | U | P0 | Fiecare schemă din `contracts/json/` validează exemplul ei din PRD-uri (păstrat ca fixture) și respinge o variantă stricată (un câmp obligatoriu lipsă) | exemplele trec; variantele stricate dau erori care numesc câmpul |
| TC-DAT-09 | DAT-04 | A | P0 | Un JSON invalid trimis la `POST /api/copilot/ask` și la `POST /api/approvals/{id}/decision` | 422, cu eroarea de validare |
| TC-DAT-10 | DAT-04 | U | P0 | În CI: tipurile Pydantic și TypeScript se generează din scheme și se compară cu cele din repo | nicio diferență (tipurile sunt la zi) |
| TC-DAT-11 | DAT-02 | I | P0 | După procesarea footage-ului: se listează toate cheile din MinIO și se compară fiecare segment al cheii cu numele personelor și cu numele originale ale fișierelor | niciun segment nu e un nume de persoană sau un nume original de fișier (de exemplu `IMG_4521.MOV`); nicio cheie nu conține `@` |

## 2. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-DAT-12 | DAT-05 | U | P1 | `make check-testdata` pe `testdata/` corect, apoi pe copii stricate: o zonă cu capacitatea greșită, persona `fara-promo` lipsă, o poză fără `DateTimeOriginal` care nu e marcată în D05, 23 de cerințe în `rider_items.json` | pe datele corecte trece; pe fiecare copie stricată pică, cu un mesaj care numește fișierul și problema |
| TC-DAT-13 | DAT-06 | I | P1 | `make reset` după o sesiune cu încărcări și randări | baza și MinIO sunt la starea de după seed (numărătorile din TC-DAT-02, niciun obiect în `raw` și `renders`) |

<!-- acoperire -->
## 3. Acoperire

Cerințe P0 și P1: 6, toate acoperite de cel puțin un test. Nu există cerințe P2.

| Cerință | Prioritate | Teste |
|---|---|---|
| DAT-01 | P0 | TC-DAT-01 |
| DAT-02 | P0 | TC-DAT-02, TC-DAT-03, TC-DAT-04, TC-DAT-05, TC-DAT-06, TC-DAT-11 |
| DAT-03 | P0 | TC-DAT-07 |
| DAT-04 | P0 | TC-DAT-08, TC-DAT-09, TC-DAT-10 |
| DAT-05 | P1 | TC-DAT-12 |
| DAT-06 | P1 | TC-DAT-13 |
