# TourMind · Teste · T23 · Tour Radar

| | |
|---|---|
| **PRD** | [23 · Tour Radar](../prd/23-tour-radar.md) |
| **Responsabil** | T2 |
| **Date** | concertele și costurile ([D01 §1.3](../date-de-test/D01-turneu-sali-bilete.md)), biletele și valorile așteptate ([D01 §3](../date-de-test/D01-turneu-sali-bilete.md)), reacțiile de la Cluj ([D04](../date-de-test/D04-reactii-cluj.md)), teaserul ([T11](T11-tour-memory-montaj.md)) |

Toate testele rulează cu `TODAY_OVERRIDE=2027-02-28`, în afară de cele care spun altfel.

## 1. Vânzările și pragul de break-even

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TR-01 | TR-01 | A | P0 | `POST /api/tours/{ecou}/ticket-sales` cu `ticket_sales.csv`, apoi același fișier încă o dată | rândurile se scriu o singură dată (upsert pe concert, dată, zonă); pornește `radar_recompute` |
| TC-TR-02 | TR-02 | U | P0 | Ritmul și proiecția pentru Iași, Brașov, Timișoara | rapoartele 0,951 / 0,645 / 1,089; culorile verde / roșu / verde; proiecțiile 856 / 645 / 800 (plafonat), rotunjite în jos |
| TC-TR-03 | TR-02 | U | P0 | Praguri și cazuri speciale: rapoartele 0,95, 0,9499, 0,85, 0,8499; un concert sold out; 75 de zile înainte | verde, galben, galben, roșu; sold out = verde, cu eticheta „sold out”; la 75 de zile se folosește 0,15 |
| TC-TR-04 | TR-05 | U | P0 | Break-even-ul: Brașov; Iași; un cost care face pragul 600 de bilete pentru Brașov | Brașov: 695 de bilete, alertă roșie; Iași: 575, fără alertă; la pragul de 600, proiecția 645 e sub 1,15 × 600 = 690, deci alertă galbenă |
| TC-TR-05 | TR-04, TR-05 | A | P0 | `GET /api/concerts/{ecou-brasov}/radar` ca tour manager; apoi pentru Timișoara | Brașov: vândut 40%, așteptat 62%, pragul 695, textul alertei cu 645, 695 și „20 de zile”, mențiunea că e o estimare; Timișoara: fără prag, cu „Adaugă costul total al concertului ca să vezi pragul” |
| TC-TR-06 | TR-05 | A | P0 | `PATCH /api/concerts/{ecou-timisoara}/costs` cu 70.000 RON | pragul se calculează (649 de bilete); proiecția 800 depășește 1,15 × 649 = 746,35, deci fără alertă |
| TC-TR-07 | TR-09 | A | P0 | `artist@` și `label@` cer cele două endpoint-uri `/radar`; încearcă `POST /api/concerts/{ecou-brasov}/proposals` și `POST /api/approvals/{id}/decision` | 200 la citire, fără `cost_total_ron`, `fees_pct`, `net_price`, `break_even` (verificat recursiv); 403 la propuneri și decizii |

## 2. Harta

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TR-08 | TR-03 | E | P0 | Ecranul turneului, cu rețeaua blocată în Playwright | harta SVG apare; 5 puncte, traseul în ordinea datelor (concertul live primul); Cluj: „Cluj · 0,62 · «Ecou»”; Iași și Timișoara verzi, Brașov roșu cu insigna de break-even |
| TC-TR-09 | TR-03 | E | P0 | Aceeași hartă, ca label | Brașov e roșu, fără insigna de break-even |

## 3. Setlistul propus

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TR-10 | TR-07 | U | P0 | Verificatorul de reguli pe: propunerea din studiul de caz; câte o propunere care încalcă fiecare dintre cele 6 reguli din [23 §8](../prd/23-tour-radar.md) | propunerea din studiul de caz trece; fiecare propunere greșită e respinsă cu regula încălcată |
| TC-TR-11 | TR-07 | U | P0 | Varianta pe reguli, pe reacțiile de la Cluj | Liniște (poziția 7) se schimbă cu Ecou (poziția 9): Scrisoare și Liniște nu mai sunt una după alta; toate cele 6 reguli sunt respectate |
| TC-TR-12 | TR-07 | I | P0 | `FakeLLM` propune o ordine care încalcă regula bisului, de două ori | o reîncercare cu erorile, apoi varianta pe reguli din TC-TR-11 |
| TC-TR-13 | TR-07 | L | P0 | Modelul real, de 5 ori, pe Brașov | toate propunerile finale respectă cele 6 reguli și despart Scrisoare de Liniște; fiecare număr din motive există în date; `data_basis` spune „1 concert (Cluj, date demonstrative)” |

## 4. Postarea și aprobarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TR-14 | TR-06 | I | P0 | `POST /api/concerts/{ecou-brasov}/proposals`, cu `FakeLLM` | propunerea validează cu `post_proposal.schema.json`; teaserul are `target_concert_id = ecou-brasov` și vine din `ecou-demo`; textul are cel mult 150 de caractere fără hashtag-uri, cel mult 5 hashtag-uri, „Brașov” și „20 martie”; momentul propus e `2027-03-02T19:00:00+02:00` |
| TC-TR-15 | TR-06 | L | P0 | Modelul real, de 5 ori | toate textele finale trec verificările din TC-TR-14; niciunul nu spune „ultimele bilete” (la 40% vândut) |
| TC-TR-16 | TR-08 | A | P0 | Decizii: aprobi setlistul; editezi textul postării și o aprobi; respingi o a doua propunere fără motiv, apoi cu motiv | setlistul planificat al Brașovului e cel propus, iar `previous_setlist` rămâne în propunere; postarea are `status = 'edited'` și `edited_payload`; teaserul devine `approved` și se poate descărca; respingerea fără motiv dă 400, cu motiv se salvează în `approvals.comment` |
| TC-TR-17 | TR-08 | E | P0 | Cardul de setlist editat prin drag & drop, cu trei piese lente una după alta | apare avertismentul pentru regula 4, iar aprobarea rămâne posibilă |
| TC-TR-18 | TR-06, TR-07 | U | P0 | Cazurile limită: niciun concert jucat; un concert sold out | propunerea de setlist e inactivă, cu „Primul concert nu are încă date”; la concertul sold out nu se generează postare automat |

## 5. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TR-19 | TR-10 | E | P1 | Harta zonelor Arenei Tâmpa | A 47,1%, B 26,7%, C 20,0%; etichetele „în picioare” și „cu locuri” |
| TC-TR-20 | TR-11 | I | P1 | Alerta Brașovului cu cardul orașului încărcat; apoi fără card | strategiile din card, cu sursele lor; fără card, sugestii etichetate „sugestii generale, fără date locale”; prima sugestie e mereu „Postează un teaser din clipurile fanilor” |
| TC-TR-21 | TR-12 | I | P1 | Un CSV care face Iașiul roșu | propunerile pentru Iași se generează automat |
| TC-TR-22 | TR-13 | I | P1 | Postarea aprobată, apoi importul `ticket_sales_2027-03-07.csv`, cu `TODAY_OVERRIDE=2027-03-07` | Brașov: 550 de bilete (55%), așteptat 71,5%, raport 0,769 (roșu), proiecția 769, alertă galbenă; panoul arată ritmul din ziua aprobării și pe cel de după 7 zile |

<!-- acoperire -->
## 6. Acoperire

Cerințe P0 și P1: 13, toate acoperite de cel puțin un test. Cerințe P2: 3, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| TR-01 | P0 | TC-TR-01 |
| TR-02 | P0 | TC-TR-02, TC-TR-03 |
| TR-03 | P0 | TC-TR-08, TC-TR-09 |
| TR-04 | P0 | TC-TR-05 |
| TR-05 | P0 | TC-TR-04, TC-TR-05, TC-TR-06 |
| TR-06 | P0 | TC-TR-14, TC-TR-15, TC-TR-18 |
| TR-07 | P0 | TC-TR-10, TC-TR-11, TC-TR-12, TC-TR-13, TC-TR-18 |
| TR-08 | P0 | TC-TR-16, TC-TR-17 |
| TR-09 | P0 | TC-TR-07 |
| TR-10 | P1 | TC-TR-19 |
| TR-11 | P1 | TC-TR-20 |
| TR-12 | P1 | TC-TR-21 |
| TR-13 | P1 | TC-TR-22 |
| TR-14 | P2 | fără test la hackathon |
| TR-15 | P2 | fără test la hackathon |
| TR-16 | P2 | fără test la hackathon |
