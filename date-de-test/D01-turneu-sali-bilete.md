# TourMind · Date de test · D01 · Turneul, sălile, biletele și bugetul

| | |
|---|---|
| **Responsabil** | N1 |
| **Fișiere** | `tour.json`, `venues/{venue_ref}.json`, `tickets/*`, `budget/ecou-brasov.json` |
| **Formate** | [02 §5.1–5.4](../prd/02-date-comune.md) |
| **Teste** | [T02](../teste/T02-date-comune.md), [T21](../teste/T21-rider-auditor.md), [T23](../teste/T23-tour-radar.md), [T24](../teste/T24-tour-planner.md) |

## 1. `tour.json`

### 1.1 Turneul

`name` „Ecou”, `artist_name` „Artist X”, `artist_tone` „cald, direct, energic”, `artist_approval_required` `false`, `aftermovie_song` = piesa live aleasă după filmare (implicit `live-1`).

### 1.2 Piesele (16)

Duratele pieselor lui Artist X sunt cele din studiul de caz. Piesele lui sunt fictive: nu au audio.

| # | `ref` | Titlu | Durată (s) | `tempo` | Piesa de titlu | Audio | Secțiuni |
|---|---|---|---|---|---|---|---|
| 1 | `inceput` | Început | 250 | `up` | nu | – | – |
| 2 | `drumul` | Drumul | 225 | `up` | nu | – | – |
| 3 | `neon` | Neon | 210 | `up` | nu | – | – |
| 4 | `ploaie` | Ploaie de vară | 260 | `slow` | nu | – | – |
| 5 | `fara-harta` | Fără hartă | 235 | `up` | nu | – | – |
| 6 | `scrisoare` | Scrisoare | 280 | `slow` | nu | – | – |
| 7 | `liniste` | Liniște | 245 | `slow` | nu | – | – |
| 8 | `foc` | Foc | 200 | `up` | nu | – | – |
| 9 | `ecou` | Ecou | 270 | `up` | da | – | `reference/ecou.sections.json` ([D05 §2](D05-concert-live-si-asseturi.md)) |
| 10 | `oras` | Oraș de noapte | 230 | `up` | nu | – | – |
| 11 | `valuri` | Valuri | 240 | `up` | nu | – | – |
| 12 | `doi` | Doi | 215 | `up` | nu | – | – |
| 13 | `ultimul-tren` | Ultimul tren | 255 | `up` | nu | – | – |
| 14 | `acasa` | Acasă | 300 | `up` | nu | – | – |
| – | `live-1` | prima piesă filmată la concertul live | durata reală | după piesă | nu | `reference/live-1.wav` | `reference/live-1.sections.json` |
| – | `live-2` | a doua piesă filmată | durata reală | după piesă | nu | `reference/live-2.wav` | `reference/live-2.sections.json` |

### 1.3 Concertele (5)

| `code` | Sala | Data | Pe scenă | `status` | `uploads_open` | Preț (RON) | `fees_pct` | Cost total (RON) | `cost_source` | `data_label` | Setlist |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ecou-demo` | `sala-live` | data filmării (decembrie 2026) | ora reală | `today` | `true` | – | – | – | – | `real` | `live-1`, `live-2` |
| `ecou-cluj` | `hala-somes` | 2027-02-27 | 21:00 | `done` | `false` | 120 | 0,10 | – | – | `demonstrativ` | standard |
| `ecou-iasi` | `sala-copou` | 2027-03-06 | 21:00 | `planned` | `false` | 120 | 0,10 | 62.000 | `manual` | `demonstrativ` | standard |
| `ecou-brasov` | `arena-tampa` | 2027-03-20 | 21:00 | `planned` | `false` | 120 | 0,10 | 75.000 | `manual` | `demonstrativ` | standard |
| `ecou-timisoara` | `clubul-bega` | 2027-03-27 | 21:00 | `planned` | `false` | 120 | 0,10 | – | – | `demonstrativ` | standard |

**Setlistul standard:** pozițiile 1–13 sunt piesele 1–13 din §1.2, în ordine; poziția 14 e `acasa`, cu `is_encore = true`.

Concertul live are data reală a filmării, deci pe harta din Tour Radar apare ca jucat, înaintea Clujului. Momentele de început ale pieselor de la Cluj vin din [D04](D04-reactii-cluj.md), nu din `tour.json`.

## 2. Sălile

### 2.1 Datele generale

| `venue_ref` | Nume | Oraș | `lat`, `lon` | Capacitate | Scenă (m) | Circuite 32 A | Ore de pregătire | Chirie (RON) | Contact producție |
|---|---|---|---|---|---|---|---|---|---|
| `hala-somes` | Hala Someș | Cluj-Napoca | 46,77, 23,59 | 1.200 | 12 × 7 | 2 | 6 | – (cere ofertă) | Mihai P., `productie@exemplu.ro` |
| `sala-copou` | Sala Copou | Iași | 47,16, 27,59 | 900 | 10 × 6 | 3 | 5 | 15.000 (estimare) | Elena V., `tehnic.copou@exemplu.ro` |
| `arena-tampa` | Arena Tâmpa | Brașov | 45,65, 25,61 | 1.000 | 14 × 8 | 4 | 6 | 20.000 (estimare) | Sorin T., `productie.tampa@exemplu.ro` |
| `clubul-bega` | Clubul Bega | Timișoara | 45,75, 21,23 | 800 | 9 × 5 | nemenționat (`null`) | 4 | 12.000 (estimare) | Cristina D., `club.bega@exemplu.ro` |
| `sala-live` | sala concertului live | orașul real | coordonatele reale | capacitatea reală | – | – | – | – | – |

Toate au `language = "ro"`, telefonul de contact `+40 7xx xxx xxx` și `data_label = "demonstrativ"`, în afară de `sala-live` (`"real"`). Sălile, persoanele și prețurile sunt fictive; coordonatele sunt ale centrelor orașelor.

### 2.2 Regulile sălilor (`rules_text`)

| Sală | `rules_text` |
|---|---|
| `hala-somes` | Standurile de merch doar în foaier. Nu se lipesc afișe pe fațadă fără acord. |
| `sala-copou` | Merch doar în holul de la intrare. Backstage-ul se închide la 01:00. Fără fum greu: detectoarele de fum sunt sensibile. |
| `arena-tampa` | Merch în foaier și pe terasa exterioară, cu acordul administrației. Afișele pe fațadă sunt interzise. În backstage intră cel mult 25 de persoane. |
| `clubul-bega` | Merch doar lângă garderobă. Descărcarea se termină până la 01:30; clubul se închide la 02:00. |

### 2.3 Zonele (`venue_zones`)

Geometria e în coordonatele planului, cu scena sus (y = 0 lângă scenă).

| Sală | Cod | Nume | `type` | Capacitate | x, y, w, h |
|---|---|---|---|---|---|
| `hala-somes` | A | Standing față | `standing` | 800 | 0, 0, 600, 300 |
| `hala-somes` | B | Tribună | `seated` | 400 | 0, 320, 600, 150 |
| `sala-copou` | A | Parter | `standing` | 600 | 0, 0, 500, 300 |
| `sala-copou` | B | Balcon | `seated` | 300 | 0, 320, 500, 120 |
| `arena-tampa` | A | Standing | `standing` | 700 | 100, 0, 500, 320 |
| `arena-tampa` | B | Tribuna stânga | `seated` | 150 | 0, 0, 90, 320 |
| `arena-tampa` | C | Tribuna dreapta | `seated` | 150 | 610, 0, 90, 320 |
| `clubul-bega` | A | Standing | `standing` | 800 | 0, 0, 500, 350 |

### 2.4 Echipamentul (`venue_equipment`)

| Categorie | Element | Hala Someș | Sala Copou | Arena Tâmpa | Clubul Bega |
|---|---|---|---|---|---|
| `monitor` | wedge | 4 | 5 | 6 | 5 |
| `monitor` | sidefill | 2 | – | 2 | 2 |
| `monitor` | drum fill | 1 | 1 | – | 1 |
| `mic` | Shure SM58 | 6 | 4 | 8 | 6 |
| `mic` | Shure SM57 | 6 | 6 | 8 | 6 |
| `mic` | Shure Beta 91A | 1 | 1 | 1 | 1 |
| `mic` | Shure Beta 58A | 2 | – | 2 | – |
| `mic` | Shure KSM9 | – | 1 | – | 1 |
| `di` | DI activ | 4 | 6 | 8 | 6 |
| `riser` | praticabil (`spec`) | 1 (2 × 2 m) | – | 1 (3 × 2 m) | 1 (2 × 1,5 m) |

„–” înseamnă că elementul nu apare în fișă. Fișa Hala Someș e cea din studiul de caz, plus monitoarele sidefill și drum fill, pe care studiul de caz nu le pomenește. Rezultatele așteptate ale comparației cu rider-ul sunt în [D02 §4](D02-rider-si-documente.md).

## 3. Biletele

### 3.1 Curba așteptată

`tickets/sales_curve.json` e exact cel din [02 §5.4](../prd/02-date-comune.md): 60 de zile 0,15 · 45 de zile 0,30 · 27 de zile 0,45 · 20 de zile 0,62 · 14 zile 0,70 · 6 zile 0,82 · 0 zile 1,00.

### 3.2 Totalurile pe zone

Biletele se vând din 2026-12-15. Totalurile cumulate:

| Concert | Zona | Capacitate | Vândut la 2027-02-28 | Vândut la 2027-03-07 (P1) |
|---|---|---|---|---|
| Cluj | A Standing față | 800 | 800 (ultima vânzare: 2027-02-26) | – |
| Cluj | B Tribună | 400 | 400 | – |
| Iași | A Parter | 600 | 468 | – |
| Iași | B Balcon | 300 | 234 | – |
| Brașov | A Standing | 700 | 330 | 440 |
| Brașov | B Tribuna stânga | 150 | 40 | 65 |
| Brașov | C Tribuna dreapta | 150 | 30 | 45 |
| Timișoara | A Standing | 800 | 392 | – |
| **Totaluri** | | | Cluj 1.200 · Iași 702 · Brașov 400 · Timișoara 392 | Brașov 550 |

### 3.3 Generarea vânzărilor zilnice

`ticket_sales.csv` se generează cu un script determinist (`scripts/gen_ticket_sales.py`), nu de mână:

- pentru fiecare concert și zonă, cumulatul în ziua `d` urmează forma curbei: `total × S(d) / S(ultima zi)`, unde `S(d)` e procentul așteptat la `days_before(d)` (interpolare liniară; la peste 60 de zile se ia 0,15);
- vânzarea zilnică e diferența dintre cumulatul zilei și al zilei anterioare, rotunjită astfel încât suma pe zonă să fie exact totalul din §3.2;
- ultima zi de vânzare: 2027-02-28 pentru concertele viitoare, 2027-02-26 pentru Cluj;
- coloanele: `concert_code,date,zone_code,sold`.

`tickets/ticket_sales_2027-03-07.csv` (P1, pentru TR-13) conține doar Brașovul, 2027-03-01 … 2027-03-07, cu diferențele din §3.2 (A +110, B +25, C +15) împărțite egal pe zile.

Testele verifică doar totalurile, nu fiecare zi.

### 3.4 Valorile așteptate în Tour Radar

| Data curentă (`TODAY_OVERRIDE`) | Concert | Zile | Vândut | Așteptat | Raport | Culoare | Proiecție | Break-even | Alertă |
|---|---|---|---|---|---|---|---|---|---|
| 2027-02-28 | Iași | 6 | 78,0% | 82,0% | 0,951 | verde | 856 | 575 | fără |
| 2027-02-28 | Brașov | 20 | 40,0% | 62,0% | 0,645 | roșu | 645 | 695 | roșie |
| 2027-02-28 | Timișoara | 27 | 49,0% | 45,0% | 1,089 | verde | 800 (plafonat) | – | „Adaugă costul total” |
| 2027-03-07 | Brașov | 13 | 55,0% | 71,5% | 0,769 | roșu | 769 | 695 | galbenă (695 ≤ 769 < 799,25) |

Pe zone, la 2027-02-28, Brașov: A 47,1%, B 26,7%, C 20,0%.

## 4. Bugetul Brașovului (`budget/ecou-brasov.json`)

Format: o listă de linii, ca `budget_lines`:

```json
[ { "category": "rent", "label": "Chiria Arena Tâmpa (estimare)", "qty": 1, "unit_cost_ron": 20000 },
  { "category": "crew", "label": "Echipa tehnică, 14 oameni × 2 zile", "qty": 28, "unit_cost_ron": 600 } ]
```

| `category` | `label` | `qty` | `unit_cost_ron` | Total (RON) |
|---|---|---|---|---|
| `rent` | Chiria Arena Tâmpa (estimare) | 1 | 20.000 | 20.000 |
| `crew` | Echipa tehnică, 14 oameni × 2 zile | 28 | 600 | 16.800 |
| `production` | Sunet și lumini suplimentare | 1 | 15.000 | 15.000 |
| `transport` | Autocar și camion | 1 | 6.000 | 6.000 |
| `accommodation` | 14 camere × 1 noapte | 14 | 300 | 4.200 |
| `marketing` | Promovare locală | 1 | 8.000 | 8.000 |
| `other` | Diverse | 1 | 5.000 | 5.000 |
| | **Total** | | | **75.000** |

**Valori de control** (preț 120 RON, comisioane 10%, capacitate 1.000): preț net 108 RON; break-even 695 de bilete (69,5%); prețul de break-even la 75% ocupare 111,11 RON; prețul recomandat 130 RON; la 120 RON: −21.000 RON la 50% ocupare, +600 RON la 70%, +22.200 RON la 90%.
