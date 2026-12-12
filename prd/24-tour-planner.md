# TourMind · PRD 24 · Tour Planner

Planificarea turneului: orașe, săli, buget și preț pe bilet.

| | |
|---|---|
| **Responsabil** | T2 |
| **Prioritate** | **cea mai mică**: se construiește doar după ce toate celelalte funcții merg; în pitch apare oricum |
| **Depinde de** | [02](02-date-comune.md) (`venues`, `venue_equipment`, `venue_zones`, `city_profiles`, `budget_lines`, `team_roster`, `concerts`) · [21](21-rider-auditor.md) (verificarea unei săli) |
| **Folosit de** | [23](23-tour-radar.md) (costul total al concertului, strategiile de promovare) · [21](21-rider-auditor.md) și [22](22-crew-copilot.md) (fișa și regulile sălii alese) |
| **Teste** | [T24](../teste/T24-tour-planner.md) |

## 1. Scop

Înainte de turneu, tour managerul alege orașele și sălile și vede cât costă fiecare concert. Agentul arată, pentru fiecare oraș, cifrele de bază, cum se promovează acolo și cât de aproape e de celelalte orașe ale turneului; pentru fiecare sală, capacitatea, fișa tehnică, prețul și regulile; iar simulatorul de buget calculează de la ce preț pe bilet (sau de la câte bilete) concertul nu pierde bani.

**Fără Tour Planner, restul aplicației funcționează:** sălile vin din seed ([02](02-date-comune.md)), iar costul total al concertului se introduce manual în Tour Radar ([23 §6](23-tour-radar.md)). Tour Planner construiește interfața peste aceleași tabele.

## 2. Utilizatori

- **Tour managerul:** tot.
- **Artistul:** vede sălile și cardurile de oraș, fără costuri (chiria sălii, bugetul, tarifele echipei) și fără editare ([01 §4](01-roluri-si-acces.md)).
- **Label-ul:** nu are acces.

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| sălile (fișe structurate) și planul lor (zone) | sala aleasă pentru fiecare concert (`concerts.venue_id`) |
| cardurile de oraș cercetate de N1 (`testdata/cities/*.md`, cu surse) | `city_profiles` |
| echipa turneului, cu tarifele pe zi | `team_roster` |
| liniile de buget introduse de tour manager | `budget_lines` și `concerts.cost_total_ron` (`cost_source = 'tour_planner'`) |
| | prețul de break-even și prețul recomandat pe bilet |

## 4. Orașele (City Insights)

- **Cardul orașului:** populația (cu sursa, de exemplu datele publice ale INS), note despre public, **metodele de promovare care funcționează acolo**, fiecare cu motivul și sursa, distanța și timpul de drum față de celelalte orașe ale turneului.
- **Conținutul e cercetat de oameni** (N1, cu ajutorul AI-ului, cu surse verificate) și **rezumat de agent**. Agentul nu inventează statistici: tot ce afișează vine din card, cu sursa lui.
- **Proximitatea:** tabelul distanțelor dintre orașele turneului (P1). Estimarea publicului comun dintre două orașe apropiate (de exemplu, localitățile dintre ele, împărțite după timpul de drum) e P2.
- Strategiile de promovare din card ajung în alerta de break-even din Tour Radar.

## 5. Sălile (Venue Finder)

- **Lista:** filtrare după oraș și capacitate.
- **Fișa sălii:** capacitate, dimensiunile scenei, circuitele de curent, echipamentul (din `venue_equipment`), prețul de închiriere, orele de pregătire înainte de eveniment, regulile (promovare, backstage, spațiul exterior pentru merch și standuri), contactul de producție, planul cu zone (din `venue_zones`).
- **„Verifică rider-ul cu sala asta”:** pornește Rider Auditor ([21](21-rider-auditor.md)) pentru sala respectivă, înainte ca ea să fie aleasă.
- **„Alege sala pentru concert”:** completează `concerts.venue_id`; fișa și regulile intră în Crew Copilot.
- Prețurile de închiriere nu sunt publice: la demo sunt estimări introduse manual, etichetate „estimare”.

## 6. Simulatorul de buget și preț pe bilet

**Liniile de buget** (`budget_lines`, pe concert):

| Categorie | Cum se calculează |
|---|---|
| `rent` (chiria sălii) | din fișa sălii sau manual |
| `crew` (echipa) | persoane × zile × tarif pe zi: manual sau, cu P1, din `team_roster` |
| `production` | sunet, lumini, backline închiriate, manual |
| `transport` | fix sau km × cost pe km |
| `accommodation` (cazare) | camere × nopți × preț pe noapte (estimat) |
| `marketing` | manual |
| `other` | manual |

**Formulele:**

- `cost_total = Σ amount_ron`;
- `net_price = preț_bilet × (1 − fees_pct)`;
- `bilete_break_even = ceil(cost_total / net_price)`;
- `preț_break_even(ocupare) = cost_total / (capacitate × ocupare × (1 − fees_pct))`;
- `preț_recomandat = rotunjit în sus la 5 RON (preț_break_even(ocupare_țintă) × (1 + marjă))`, cu ocuparea țintă implicită 75% și marja implicită 15%, ambele modificabile.

**Interfața simulatorului:** liniile de buget editabile; cursoare pentru prețul biletului și ocupare; rezultatul afișat live: costul total, biletele necesare ca să nu pierzi bani (și procentul din capacitate), prețul de break-even, prețul recomandat; un tabel de sensibilitate: pentru ocupare de 50%, 70% și 90%, prețul de break-even și profitul sau pierderea la prețul ales. Butonul „Folosește în Tour Radar” scrie `cost_total_ron`, `ticket_price_ron` și `fees_pct` în concert.

**Exemplul din seed, Brașov** (`testdata/budget/ecou-brasov.json`, valori demonstrative; capacitate 1.000, preț 120 RON, comisioane 10%):

| Categorie | Linie | Cantitate × cost unitar | Total (RON) |
|---|---|---|---|
| `rent` | Chiria Arena Tâmpa (estimare) | 1 × 20.000 | 20.000 |
| `crew` | Echipa tehnică, 14 oameni × 2 zile | 28 × 600 | 16.800 |
| `production` | Sunet și lumini suplimentare | 1 × 15.000 | 15.000 |
| `transport` | Autocar și camion | 1 × 6.000 | 6.000 |
| `accommodation` | 14 camere × 1 noapte | 14 × 300 | 4.200 |
| `marketing` | Promovare locală | 1 × 8.000 | 8.000 |
| `other` | Diverse | 1 × 5.000 | 5.000 |
| | **Total** | | **75.000** |

Rezultă: preț net 108 RON; pragul de 695 de bilete (69,5% din capacitate); prețul de break-even la 75% ocupare, 111,11 RON, deci prețul recomandat 130 RON (111,11 × 1,15 = 127,78, rotunjit în sus la 5 RON). La 120 RON: pierdere de 21.000 RON la 50% ocupare, profit de 600 RON la 70% și de 22.200 RON la 90%.

Simulatorul e o estimare, nu consultanță financiară sau fiscală; comisioanele și taxele pe bilet sunt un singur procent configurabil (`fees_pct`), de stabilit cu contabilul.

## 7. Cazarea

- Estimarea costului: camere × nopți × preț pe noapte, introdus manual (P1), care intră automat în linia `accommodation` a bugetului.
- Link-uri de căutare pentru oraș și date, care deschid site-urile de cazare (P1). Integrarea directă cu Booking sau Airbnb cere acces de partener la API-urile lor, așa că rămâne pentru viitor.

## 8. Echipa și documentele

- **Echipa turneului** (`team_roster`): nume, rol, telefon, email, tarif pe zi, disponibilitate, persoana de rezervă. Vizibilă doar tour managerului (P1). Tarifele intră în linia `crew` a bugetului.
- **Contractele și documentele** se încarcă în documentele turneului, cu vizibilitate `managers` ([22](22-crew-copilot.md)), deci Crew Copilot le poate folosi doar pentru tour manager (P1).

## 9. Cerințe

| ID | Cerință | Prioritate în cadrul funcției |
|---|---|---|
| TP-01 | Lista sălilor și fișa sălii, cu planul pe zone | P0 |
| TP-02 | Simulatorul de buget cu formulele și interfața din §6 | P0 |
| TP-03 | „Folosește în Tour Radar” (costul total, prețul, comisioanele) | P0 |
| TP-04 | „Alege sala pentru concert” | P0 |
| TP-05 | „Verifică rider-ul cu sala asta” | P1 |
| TP-06 | Cardurile de oraș, cu surse | P1 |
| TP-07 | Distanțele dintre orașele turneului | P1 |
| TP-08 | Echipa turneului și tarifele, legate de buget | P1 |
| TP-09 | Cazarea estimată și link-urile de căutare | P1 |
| TP-10 | Estimarea publicului comun dintre orașe apropiate | P2 |
| TP-11 | Disponibilitatea sălilor și cererea de ofertă (email `mailto:` către sală) | P2 |

## 10. Viitor (în pitch, nu în cod)

- **Booking direct** al sălilor, cu disponibilitate în timp real (cere parteneriate cu sălile).
- **Review-uri de la alți artiști** care au cântat în aceeași sală (o platformă nouă nu are încă review-uri, deci la demo ar fi inventate).
- **Local Scout:** artiști locali pentru deschideri, scenografie și materiale de promovare, cu reach-ul și portofoliul lor (API-ul oficial Instagram nu permite căutarea liberă de profiluri, iar colectarea automată a datelor încalcă termenii platformei).
- **Layout de turneu din date de streaming:** alegi o țară sau un continent și primești orașele cu cel mai mare public și setlistul potrivit fiecăruia (cere surse de date plătite).

## 11. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| GET | `/api/venues?city=&min_capacity=&max_capacity=` | tour manager, artist | lista sălilor |
| GET | `/api/venues/{venue_id}` | tour manager, artist (fără `rent_price_ron`) | fișa sălii, cu echipament și zone |
| PUT | `/api/concerts/{concert_id}/venue` | tour manager | `{venue_id}` |
| GET | `/api/cities/{city}` | tour manager, artist | cardul orașului |
| GET | `/api/concerts/{concert_id}/budget` | tour manager | liniile și rezultatele calculate |
| PUT | `/api/concerts/{concert_id}/budget` | tour manager | salvează liniile |
| POST | `/api/concerts/{concert_id}/budget/apply` | tour manager | scrie costul total și prețul în concert |
| GET / PUT | `/api/tours/{tour_id}/team` | tour manager | echipa turneului (P1) |

## 12. Interfață

- **Planificare → Orașe:** cardurile orașelor turneului, cu sursele vizibile; tabelul distanțelor.
- **Planificare → Săli:** filtre, listă, fișa sălii cu planul pe zone; butoanele „Verifică rider-ul” și „Alege pentru concert”.
- **Planificare → Buget:** simulatorul din §6, pe concert.
- **Planificare → Echipă:** tabelul echipei (P1).

## 13. Criterii de acceptare

- [ ] Pentru Brașov, cu liniile de buget din seed (total 75.000 RON), preț 120 RON și comisioane 10%, simulatorul arată 695 de bilete ca prag (69,5% din capacitate) și prețul recomandat de 130 RON.
- [ ] Tabelul de sensibilitate la 120 RON arată −21.000 RON la 50% ocupare, +600 RON la 70% și +22.200 RON la 90%.
- [ ] „Folosește în Tour Radar” scrie costul în concert, iar Tour Radar arată aceeași alertă ca în [23 §6](23-tour-radar.md), cu `cost_source = 'tour_planner'`.
- [ ] Prețul recomandat se recalculează live când se schimbă ocuparea, prețul sau o linie de buget.
- [ ] Fiecare cifră și strategie din cardul orașului are sursa afișată.
- [ ] Conturile `artist` și `label` primesc 403 la endpoint-urile de buget și echipă; artistul primește fișa sălii fără prețul de închiriere.

## 14. Cazuri limită

- **Sală fără preț de închiriere:** linia `rent` rămâne goală, cu nota „cere ofertă”; simulatorul calculează cu restul.
- **Capacitate zero sau lipsă:** prețul de break-even nu se calculează; mesaj explicit.
- **Oraș fără card:** „Nu avem încă date despre acest oraș”; Tour Radar folosește sugestiile generale.

## 15. Riscuri

| Risc | Răspuns |
|---|---|
| Date inventate despre orașe sau săli | carduri cercetate de oameni, cu surse; prețurile marcate „estimare” |
| Funcția ia timp de la cele must have | cea mai mică prioritate; se taie prima ([00 §4](00-overview.md)) |
| Simulatorul e luat drept sfat financiar | mesajul din §6, vizibil în interfață |

## 16. Întrebări deschise

1. Ce orașe primesc carduri la demo (propunere: cele 4 ale turneului)?
2. Cine cercetează prețurile orientative de închiriere și ce surse sunt acceptabile?
