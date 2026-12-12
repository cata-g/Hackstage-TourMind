# TourMind · Teste · T00 · Strategia de testare

> Se citește înaintea documentelor T01–T24. Spune ce tipuri de teste avem, cum tratăm LLM-ul, ce rulează unde și când e gata o funcție.

| | |
|---|---|
| **Responsabili** | T1 și T2 (fiecare pentru PRD-urile lui) · N1 (testele manuale și evaluările) |
| **Date** | [date-de-test/D00](../date-de-test/D00-index.md) |
| **PRD-uri** | [prd/00](../prd/00-overview.md) … [prd/24](../prd/24-tour-planner.md) |

## 1. Principiu

Fiecare cerință P0 și P1 dintr-un PRD are cel puțin un caz de test. Cazurile de test sunt specificații: codul lor îl scrie Claude Code la eveniment, în același PR cu funcția. Un issue e gata când trec testele legate de cerințele lui.

## 2. Tipuri de test

| Cod | Tip | Cum | Unde rulează |
|---|---|---|---|
| U | unitar | pytest (backend) sau Vitest (frontend), fără servicii | la fiecare commit, în CI |
| I | integrare | pytest cu Postgres + pgvector și MinIO din `docker-compose`, după `make reset` | la fiecare PR, în CI |
| A | API | pytest + `httpx` pe FastAPI, cu conturile de demo (`tm@`, `artist@`, `crew@`, `label@`, `foto@`) și un token de fan | la fiecare PR, în CI |
| E | end-to-end | Playwright; pagina fanului pe viewport de telefon (WebKit, pentru Safari, și Chromium), restul pe 1440 × 900 | înainte de merge pe `main`, local |
| L | evaluare LLM | modelul real, rulat de mai multe ori pe același input, cu prag de reușită | `make eval`, de mână, după schimbări de prompt |
| M | manual | pași scriși în test, bifați de un om | la repetiții |
| P | performanță | cronometrat pe laptopul de demo | la orele 2, 14 și la repetiții |

## 3. LLM-ul în teste

- Clientul LLM e o interfață injectată. Testele U, I și A folosesc `FakeLLM`, niciodată modelul real.
- `FakeLLM` are trei moduri: **răspuns înregistrat** (fixtures în `tests/fixtures/llm/`, salvate dintr-o rulare reală), **răspuns invalid** (JSON stricat sau care încalcă schema, ca să se testeze reîncercarea și varianta pe reguli) și **indisponibil** (timeout, pentru șabloanele de rezervă).
- Testele L folosesc modelul real și raportează procentul de reușită. Pragurile sunt în fiecare test (de exemplu „cel puțin 4 din 5 rulări”). Un test L picat nu blochează merge-ul, dar blochează demo-ul dacă e P0.
- În modul demo (`DEMO_MODE=1`), răspunsurile LLM pentru scenariu se salvează și se redau ([00 §11](../prd/00-overview.md)); testele rulează fără `DEMO_MODE`, cu excepția celor care îl verifică.

## 4. Datele și mediul

- Înainte de testele I, A și E: `make reset` (baza și MinIO goale, apoi seed-ul din `testdata/`).
- Testele care țin de dată folosesc `TODAY_OVERRIDE` (de exemplu `2027-02-28` pentru Tour Radar).
- Footage-ul de test se procesează o dată pe rulare; testele care au nevoie doar de rezultate pornesc de la un dump al bazei după procesare (`make seed-processed`), ca suita să ruleze în câteva minute.
- Emailurile merg într-un container Mailpit, citit din teste prin API-ul lui.

## 5. Comenzi

| Comandă | Ce rulează |
|---|---|
| `make test` | U + I + A |
| `make test-e2e` | E |
| `make eval` | L (cu cheia API din `.env`) |
| `make perf` | P, cu raport de timpi în `README` |
| `make check-testdata` | verificarea fișierelor din `testdata/` ([D00 §3](../date-de-test/D00-index.md)) |

GitHub Actions rulează `make test` la fiecare PR. Secretele stau în `.env` și în secretele repo-ului, nu în cod.

## 6. Convenții

- ID-ul unui caz de test: `TC-{prefixul cerințelor}-{nn}`, de exemplu `TC-TMI-07`. Numele funcției de test începe cu ID-ul: `test_tc_tmi_07_sync_accuracy`.
- Coloana „Acoperă” trimite la ID-urile cerințelor din PRD. Un test poate acoperi mai multe cerințe.
- Prioritatea testului e cea mai mare prioritate dintre cerințele acoperite.
- Issue-urile din GitHub listează ID-urile testelor în secțiunea „Gata când”.
- Valorile așteptate vin din `date-de-test/`; un test nu inventează cifre.

## 7. Când e gata pentru demo

- Toate testele P0 de tip U, I, A și E trec pe `main`.
- Testele L P0 trec pragul la ultima rulare `make eval`.
- Testele M și P P0 sunt bifate la ultima repetiție, cu data și numele celui care a verificat.
- Cerințele P2 nu au teste la hackathon; fiecare document le listează la „Acoperire”.

## 8. Ce nu testăm la hackathon

Încărcarea cu sute de utilizatori simultan, testele de securitate avansate (pentest), compatibilitatea cu toate modelele de telefon, cerințele P2.

## 9. Documentele

| Document | Cerințe |
|---|---|
| [T01](T01-roluri-si-acces.md) | ROL |
| [T02](T02-date-comune.md) | DAT |
| [T10](T10-tour-memory-ingest.md) | TMI |
| [T11](T11-tour-memory-montaj.md) | TMM |
| [T20](T20-show-report.md) | SR |
| [T21](T21-rider-auditor.md) | RID |
| [T22](T22-crew-copilot.md) | CC |
| [T23](T23-tour-radar.md) | TR |
| [T24](T24-tour-planner.md) | TP |
