# TourMind · Teste · T24 · Tour Planner

| | |
|---|---|
| **PRD** | [24 · Tour Planner](../prd/24-tour-planner.md) (cea mai mică prioritate) |
| **Responsabil** | T2, doar dacă rămâne timp |
| **Date** | sălile ([D01 §2](../date-de-test/D01-turneu-sali-bilete.md)), bugetul Brașovului ([D01 §4](../date-de-test/D01-turneu-sali-bilete.md)), cardurile de oraș ([D05 §6](../date-de-test/D05-concert-live-si-asseturi.md)) |

Prioritățile de mai jos sunt cele din interiorul funcției ([24 §9](../prd/24-tour-planner.md)): dacă Tour Planner nu se face, testele lui nu se rulează.

## 1. Sălile

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TP-01 | TP-01 | E | P0 | Lista sălilor filtrată după capacitate 900–1.000; fișa Arenei Tâmpa | apar Sala Copou și Arena Tâmpa; fișa arată capacitatea, scena 14 × 8 m, 4 circuite de 32 A, echipamentul, planul cu cele 3 zone, regulile, contactul și chiria cu eticheta „estimare” |
| TC-TP-02 | TP-04 | A | P0 | `PUT /api/concerts/{ecou-timisoara}/venue` cu `sala-copou`, apoi Q10 adaptată („Unde se poate vinde merch la Timișoara?”) | `concerts.venue_id` se schimbă; Crew Copilot răspunde din regulile Sălii Copou |
| TC-TP-03 | TP-01 | A | P0 | `artist@` cere `GET /api/venues/{arena-tampa}`; `label@` cere `GET /api/venues` | artistul primește fișa fără `rent_price_ron`; label-ul primește 403 |

## 2. Simulatorul de buget

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TP-04 | TP-02 | U | P0 | Formulele pe liniile Brașovului, preț 120 RON, comisioane 10%, capacitate 1.000 | total 75.000; preț net 108; break-even 695 de bilete (69,5%); prețul de break-even la 75% 111,11 RON; prețul recomandat 130 RON; la 120 RON: −21.000 / +600 / +22.200 RON la 50% / 70% / 90% ocupare |
| TC-TP-05 | TP-02 | E | P0 | Cursorul de ocupare mutat la 70%, apoi prețul la 130 RON, apoi linia de marketing la 10.000 | rezultatele se recalculează la fiecare schimbare, fără reîncărcarea paginii |
| TC-TP-06 | TP-02 | U | P0 | Sala Hala Someș, fără chirie; o sală de test cu capacitatea 0 | linia de chirie rămâne goală, cu „cere ofertă”, iar restul se calculează; la capacitatea 0, prețul de break-even nu se calculează și apare un mesaj |
| TC-TP-07 | TP-03 | A | P0 | `POST /api/concerts/{ecou-brasov}/budget/apply` | `cost_total_ron = 75000`, `ticket_price_ron = 120`, `fees_pct = 0,10`, `cost_source = 'tour_planner'`; Tour Radar arată aceeași alertă roșie (695 față de 645) |
| TC-TP-08 | TP-02, TP-03 | A | P0 | `artist@` și `label@` cer `GET /api/concerts/{ecou-brasov}/budget` și `GET /api/tours/{ecou}/team` | 403 |

## 3. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TP-09 | TP-05 | A | P1 | „Verifică rider-ul cu sala asta” pe Arena Tâmpa, din planificarea Clujului (`POST /api/concerts/{ecou-cluj}/rider-audits` cu `venue_id = arena-tampa`) | rezultatul e cel al Arenei Tâmpa (22 verzi, 1 galben, 1 roșu), salvat cu `venue_id = arena-tampa` |
| TC-TP-10 | TP-06 | E | P1 | Cardul Brașovului | fiecare cifră și fiecare metodă de promovare are sursa afișată, cu link |
| TC-TP-11 | TP-07 | E | P1 | Tabelul distanțelor | distanțele și timpii de drum din `city_profiles.neighbors`, pentru toate perechile de orașe ale turneului |
| TC-TP-12 | TP-08 | A | P1 | Se adaugă prin `PUT /api/tours/{ecou}/team` 14 oameni cu tariful de 600 RON pe zi; linia `crew` a Brașovului, pentru 2 zile | linia `crew` devine 16.800 RON, ca în bugetul din seed; `artist@` primește 403 la echipă |
| TC-TP-13 | TP-09 | E | P1 | Cazarea: 14 camere × 1 noapte × 300 RON; link-urile de căutare | linia `accommodation` devine 4.200 RON; link-urile deschid căutarea pentru oraș și date |

<!-- acoperire -->
## 4. Acoperire

Cerințe P0 și P1: 9, toate acoperite de cel puțin un test. Cerințe P2: 2, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| TP-01 | P0 | TC-TP-01, TC-TP-03 |
| TP-02 | P0 | TC-TP-04, TC-TP-05, TC-TP-06, TC-TP-08 |
| TP-03 | P0 | TC-TP-07, TC-TP-08 |
| TP-04 | P0 | TC-TP-02 |
| TP-05 | P1 | TC-TP-09 |
| TP-06 | P1 | TC-TP-10 |
| TP-07 | P1 | TC-TP-11 |
| TP-08 | P1 | TC-TP-12 |
| TP-09 | P1 | TC-TP-13 |
| TP-10 | P2 | fără test la hackathon |
| TP-11 | P2 | fără test la hackathon |
