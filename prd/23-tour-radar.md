# TourMind · PRD 23 · Tour Radar

Turneul ca întreg: unde se vinde greu, unde ești sub pragul de break-even și ce faci în orașul următor.

| | |
|---|---|
| **Responsabil** | T2 |
| **Prioritate** | must have |
| **Depinde de** | [02](02-date-comune.md) (`ticket_sales`, `sales_curve`, `concerts`, `venues`, `venue_zones`, `approvals`, `setlist`) · [10](10-tour-memory-ingest.md) (`reactions`) · [11](11-tour-memory-montaj.md) (teaserul) · [24](24-tour-planner.md) (opțional: costuri, carduri de oraș) |
| **Folosit de** | concertul următor (setlistul aprobat) · tour managerul (postarea aprobată) |
| **Teste** | [T23](../teste/T23-tour-radar.md) |

## 1. Scop

Pe o hartă a turneului se văd orașele deja jucate, cu reacția publicului, și cele care urmează, colorate după ritmul vânzărilor. Pentru un oraș rămas în urmă, agentul arată dacă vânzările acoperă costurile și propune două acțiuni: o postare de promovare cu teaserul făcut din clipurile fanilor de la un concert anterior și un setlist ajustat după reacțiile reale de până atunci. Nimic nu se aplică și nu se publică fără aprobarea tour managerului.

## 2. Utilizatori

- **Tour managerul:** tot, inclusiv costurile, break-even-ul și aprobarea.
- **Artistul** și **label-ul:** văd harta, ritmul vânzărilor și propunerile, **fără costuri și break-even** și fără aprobare ([01 §4](01-roluri-si-acces.md)).

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| `ticket_sales` (vânzări zilnice, pe zone), `sales_curve` | statusul fiecărui oraș: ritm, proiecție, break-even |
| `concerts` (dată, preț, comisioane, cost total), `venues`, `venue_zones` | harta turneului, harta zonelor |
| `reactions` din concertele jucate | propunerea de setlist (`approvals`, `kind = 'setlist'`) |
| teaserul (`renders.kind = 'teaser'`) | propunerea de postare (`approvals`, `kind = 'post'`) |
| opțional: `city_profiles.promo_methods` (Tour Planner) | |

**Data curentă:** în producție, ziua de azi în fusul orar al turneului. În modul demo, `TODAY_OVERRIDE=2027-02-28`, ca exemplele din studiul de caz să aibă sens.

## 4. Harta turneului

- **Harta României ca SVG static, fără internet** (P0): contur simplificat, orașele plasate după `venues.lat/lon` cu o proiecție simplă pe zona României. Hartă cu tile-uri (Leaflet + OpenStreetMap) e P2, pentru că depinde de rețea.
- Traseul unește concertele în ordinea datelor.
- **Concertele jucate:** punct neutru, cu reacția medie a serii și momentul serii („Cluj · 0,62 · «Ecou»”).
- **Concertele viitoare:** colorate după ritmul vânzărilor (§5); pentru tour manager, cu o insignă de avertizare dacă sunt sub pragul de break-even (§6).
- Click pe oraș → panoul orașului: vânzări, break-even, harta zonelor, propunerile.

## 5. Ritmul vânzărilor (cod)

Pentru fiecare concert viitor:

- `sold_to_date` = suma `ticket_sales.sold` până azi (toate zonele);
- `capacity` = `venues.capacity_total` (zonele servesc doar la harta zonelor, §7);
- `sold_pct = sold_to_date / capacity`;
- `days_before` = zilele până la concert;
- `expected_pct` = valoarea din `sales_curve` la `days_before`, cu interpolare liniară; în afara intervalului curbei (de exemplu la peste 60 de zile) se ia valoarea capătului cel mai apropiat;
- `ratio = sold_pct / expected_pct` → **verde** ≥ 0,95 · **galben** 0,85–0,95 · **roșu** < 0,85; un concert sold out e verde, cu eticheta „sold out”;
- **proiecția** până la concert: `projected = min(capacity, sold_to_date / expected_pct)`, rotunjită în jos la bilet.

Exemplu, pe datele demonstrative, la 28 februarie 2027:

| Oraș | Zile până la concert | Vândut | Așteptat | Raport | Status | Proiecție |
|---|---|---|---|---|---|---|
| Iași | 6 | 702 / 900 (78%) | 82% | 0,95 | verde | 856 |
| Brașov | 20 | 400 / 1.000 (40%) | 62% | 0,65 | **roșu** | 645 |
| Timișoara | 27 | 392 / 800 (49%) | 45% | 1,09 | verde | 800 (plafonat la capacitate) |

Curba așteptată e o ipoteză de lucru și apare ca atare în interfață („curbă de vânzare estimată”).

## 6. Pragul de break-even (alerta)

- **Costul total al concertului** (`concerts.cost_total_ron`) vine din bugetul din Tour Planner (`cost_source = 'tour_planner'`) sau e introdus manual (`'manual'`), direct în panoul orașului.
- `net_price = ticket_price_ron × (1 − fees_pct)`;
- `break_even = ceil(cost_total_ron / net_price)` bilete;
- **alertă roșie** dacă `projected < break_even` („risc de pierdere”); **galbenă** dacă `projected < 1,15 × break_even` („aproape de prag”).
- **Exemplu Brașov** (seed): preț 120 RON, comisioane 10% → 108 RON net; cost total 75.000 RON → pragul e **695 de bilete**. Proiecția e 645 → alertă roșie: „La ritmul actual vinzi aproximativ 645 de bilete. Ca să nu pierzi bani îți trebuie 695. Mai sunt 20 de zile.”
- **Sub alertă, strategiile de promovare:** din cardul orașului (Tour Planner, cu sursele lor) sau, dacă nu există, sugestii generale scrise de LLM, etichetate „sugestii generale, fără date locale” (P1). Prima sugestie e mereu „Postează un teaser din clipurile fanilor”, care deschide propunerea din §9.
- Fără cost total, panoul afișează „Adaugă costul total al concertului ca să vezi pragul”, cu câmpul de completat.
- Textul alertei spune că e o estimare, nu consultanță financiară.
- Pragul și alerta există doar pentru tour manager. Artistul și label-ul văd doar culoarea ritmului vânzărilor.

## 7. Harta zonelor

- Planul sălii din `venue_zones` (dreptunghiuri desenate ca SVG), fiecare zonă colorată după procentul vândut (`sold` pe zonă / capacitatea zonei), cu eticheta tipului: „cu locuri” (`seated`) sau „în picioare” (`standing`).
- Colorarea pe locuri individuale în zonele `seated` e P2 (cere date de vânzare pe loc).
- Fără zone definite pentru sală, harta zonelor nu apare.

## 8. Setlistul ajustat (propunere)

**Datele (cod):** pentru fiecare piesă, media `reactions.mean` pe concertele jucate ale turneului, ponderată cu `n_users`, fără valorile marcate `insufficient`; plus numărul de concerte pe care se bazează. Piesele fără date apar ca „fără date”.

**Regulile (verificate de cod):**

1. Aceleași piese, doar în altă ordine: nu se scoate și nu se adaugă nicio piesă.
2. Piesele de bis (`setlist.is_encore`) rămân la final, în aceeași ordine.
3. Piesa de deschidere rămâne prima.
4. Nu există trei piese lente (`tempo = 'slow'`) una după alta.
5. Cel mult 4 piese își schimbă poziția față de setlistul planificat al concertului.
6. O piesă „fără date” nu se mută pe baza datelor.

Pentru propunerea LLM-ului, regulile sunt blocante. Când tour managerul editează propunerea, regulile încălcate apar doar ca avertismente: decizia e a lui.

**LLM-ul** primește setlistul planificat (poziție, `songs.ref`, titlu, tempo, scor, număr de concerte) și regulile, și returnează propunerea după `contracts/json/setlist_proposal.schema.json`. `changes` conține fiecare piesă care își schimbă poziția, cu motivul; `previous_setlist` păstrează ordinea anterioară. Exemplul din studiul de caz, pentru Brașov:

```json
{ "target_concert_id": "…", "data_basis": "1 concert (Cluj, date demonstrative)",
  "previous_setlist": ["inceput", "drumul", "neon", "ploaie", "fara-harta", "scrisoare", "liniste", "foc", "ecou", "oras", "valuri", "doi", "ultimul-tren", "acasa"],
  "setlist": ["inceput", "drumul", "neon", "ploaie", "fara-harta", "scrisoare", "foc", "ecou", "oras", "liniste", "valuri", "doi", "ultimul-tren", "acasa"],
  "changes": [
    { "song": "foc", "from": 8, "to": 7, "reason": "Scrisoare (0,33) și Liniște (0,29) au fost cele mai slabe momente, una după alta. Foc (0,81) rupe golul." },
    { "song": "ecou", "from": 9, "to": 8, "reason": "Momentul serii la Cluj (media 0,88), adus cu o poziție mai devreme." },
    { "song": "oras", "from": 10, "to": 9, "reason": "Ritmată (0,66), ține energia după Ecou." },
    { "song": "liniste", "from": 7, "to": 10, "reason": "Păstrată, ca pauză acustică între piese ritmate, nu în blocul lent." } ] }
```

Fiecare număr dintr-un motiv trebuie să existe în datele primite (aceeași verificare ca în [20 §6](20-show-report.md)). La o regulă încălcată: o reîncercare cu erorile, apoi varianta pe reguli (cod): în blocul lent (două sau mai multe piese lente una după alta) cu media cea mai mică, piesa cea mai slabă se schimbă cu cea mai bună piesă ritmată aflată la cel mult 3 poziții distanță. Fără bloc lent, varianta pe reguli nu propune nicio schimbare.

Propunerea afișează clar baza de date („pe baza unui singur concert: Cluj”) și se recalculează după fiecare concert.

## 9. Postarea de promovare (propunere)

- **Teaserul:** cel mai recent teaser cu `target_concert_id` = concertul promovat ([11 §5.3](11-tour-memory-montaj.md)). E făcut din clipurile **concertului sursă**: cel mai recent concert jucat care are materiale cu consimțământ opțional (la demo, concertul live; datele demonstrative de la Cluj nu au clipuri). Dacă teaserul nu există, butonul „Generează teaserul” pornește `montage_tour` doar pentru teaser.
- **Textul (LLM):** în română, cel mult 150 de caractere + cel mult 5 hashtag-uri, cu îndemnul la acțiune (link de bilete sau „bilete în bio”), în tonul turneului (`tours.artist_tone`). Pomenește orașul și data concertului promovat și orașul concertului sursă (în studiul de caz: „Așa a sunat Clujul…”). Nu afirmă nimic ce nu reiese din date (de exemplu „ultimele bilete” doar dacă procentul vândut o susține).
- **Verificare (cod):** orașul și data concertului promovat apar în text; lungimea e respectată; numerele există în date.
- **Platforme și moment:** Instagram Reels și TikTok. Momentul propus implicit e prima zi de marți, miercuri sau joi de după ziua propunerii, la 19:00 ora locală; tour managerul îl poate schimba. În studiul de caz, propunerea din duminica de 28 februarie dă marți, 2 martie, ora 19:00. Recomandarea de țintire („promovează în zona Brașov”) e doar text.
- Schema: `contracts/json/post_proposal.schema.json`. Exemplul din studiul de caz:

```json
{ "target_concert_id": "…", "source_concert_id": "…", "teaser_render_id": "…",
  "caption": "Așa a sunat Clujul la «Ecou». Brașov, pe 20 martie e rândul vostru. Bilete în bio.",
  "hashtags": ["#ArtistX", "#Ecou", "#Brasov"], "platforms": ["instagram_reels", "tiktok"],
  "proposed_at": "2027-03-02T19:00:00+02:00", "targeting_note": "Promovează în zona Brașov." }
```

## 10. Aprobarea

- Graful `radar_proposals` (LangGraph) se termină cu o pauză care așteaptă decizia unui om. Propunerile se salvează în `approvals` cu `status = 'proposed'`.
- Tour managerul alege, pentru fiecare propunere: **Aprobă**, **Editează** (textul postării; ordinea pieselor prin drag & drop, cu regulile afișate ca avertismente, §8) sau **Respinge** (cu motiv, în `approvals.comment`).
- **Postare aprobată** → teaserul e aprobat odată cu ea ([01 §6](01-roluri-si-acces.md)); apar „Descarcă teaserul” și „Copiază textul”. Nu se publică nimic automat.
- **Setlist aprobat** → devine setlistul planificat (`setlist`) al concertului; ordinea veche rămâne în propunere (`previous_setlist`).

## 11. Actualizarea

- `radar_recompute` rulează după importul unui CSV de vânzări, după recalcularea reacțiilor unui concert jucat și la cerere (P0); zilnic (P2).
- Propunerile se generează la cerere, cu butonul „Propune acțiuni” din panoul orașului (P0), sau automat pentru orașele care devin roșii (P1).
- După o postare aprobată, panoul orașului compară ritmul vânzărilor din ziua aprobării cu cel de după 7 zile (P1), ca în studiul de caz.

## 12. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| TR-01 | Importul CSV de vânzări (upsert pe concert, dată, zonă) | P0 |
| TR-02 | Ritmul vânzărilor, statusul și proiecția după §5 | P0 |
| TR-03 | Harta SVG offline cu traseul, concertele jucate și cele viitoare colorate | P0 |
| TR-04 | Panoul orașului cu vânzări, proiecție și break-even | P0 |
| TR-05 | Break-even și alerta din §6, cu costul introdus manual când lipsește Tour Planner | P0 |
| TR-06 | Propunerea de postare cu teaserul, textul verificat și aprobarea | P0 |
| TR-07 | Propunerea de setlist cu regulile, verificarea și varianta pe reguli | P0 |
| TR-08 | Aprobă / Editează / Respinge, cu `approvals` și efectele din §10 | P0 |
| TR-09 | Artistul și label-ul nu primesc din API costul total, comisioanele și break-even-ul | P0 |
| TR-10 | Harta zonelor cu procentul vândut pe zonă | P1 |
| TR-11 | Strategii de promovare: din cardurile de oraș sau sugestii generale etichetate | P1 |
| TR-12 | Propuneri generate automat pentru orașele roșii | P1 |
| TR-13 | Ritmul vânzărilor la 7 zile după o postare aprobată | P1 |
| TR-14 | Colorare pe locuri individuale în zonele `seated` | P2 |
| TR-15 | Hartă cu tile-uri (Leaflet) | P2 |
| TR-16 | Recalculare zilnică | P2 |

## 13. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/tours/{tour_id}/ticket-sales` | tour manager | importă CSV-ul → `radar_recompute` |
| GET | `/api/tours/{tour_id}/radar` | tour manager; artist și label fără costuri | harta: concertele cu status, reacții, ritm, proiecție și, pentru tour manager, break-even |
| GET | `/api/concerts/{concert_id}/radar` | la fel | panoul orașului: vânzări pe zile și zone, propunerile curente și, pentru tour manager, costurile și break-even-ul |
| PATCH | `/api/concerts/{concert_id}/costs` | tour manager | `{cost_total_ron, ticket_price_ron, fees_pct}` |
| POST | `/api/concerts/{concert_id}/proposals` | tour manager | pornește `radar_proposals` (postare + setlist) |
| POST | `/api/approvals/{approval_id}/decision` | tour manager | `{decision: "approve" \| "edit" \| "reject", edited_payload?, comment?}` |

## 14. Interfață

- **Ecranul turneului:** harta în stânga, lista concertelor în dreapta (oraș, dată, status, procent vândut, alertă).
- **Panoul orașului:**
  - vânzările: procent vândut față de așteptat, un grafic mic al vânzărilor cumulate pe zile, cu curba așteptată și (pentru tour manager) linia de break-even;
  - alerta de break-even, cu strategiile (tour manager);
  - harta zonelor;
  - cele două propuneri, ca două carduri: **Postare** (previzualizarea teaserului, textul editabil, platformele, momentul) și **Setlist** (lista cu schimbările evidențiate și motivul fiecăreia, „pe baza a N concerte”); fiecare cu Aprobă / Editează / Respinge.

## 15. Criterii de acceptare

Pe datele demonstrative, cu `TODAY_OVERRIDE=2027-02-28`:

- [ ] Iași verde (raport 0,95), Brașov roșu (0,65), Timișoara verde (1,09), cu proiecțiile din §5.
- [ ] Brașov: pragul de break-even 695 de bilete și alerta roșie cu proiecția de 645.
- [ ] Propunerea de setlist pentru Brașov respectă cele 6 reguli din §8 (test automat pe 5 generări) și desparte „Scrisoare” de „Liniște” (în studiul de caz: „Foc” pe poziția 7, „Liniște” pe 10). Varianta pe reguli, forțată într-un test, desparte și ea cele două piese.
- [ ] Propunerea de postare conține „Brașov” și „20 martie”, are cel mult 150 de caractere fără hashtag-uri, e propusă pentru marți, 2 martie, ora 19:00, și folosește teaserul cu cardul final pentru Brașov.
- [ ] După aprobarea setlistului, setlistul planificat al concertului din Brașov e cel aprobat.
- [ ] După aprobarea postării, teaserul are `status = 'approved'` și se poate descărca.
- [ ] Conturile `artist` și `label` primesc răspunsurile de la `/radar` fără `cost_total_ron`, `fees_pct` și break-even.
- [ ] Harta se afișează corect fără conexiune la internet.

## 16. Cazuri limită

- **Niciun concert jucat încă:** propunerea de setlist e inactivă („Primul concert nu are încă date”); ritmul vânzărilor funcționează.
- **Fără date de vânzare pentru un concert:** status gri, „fără date de vânzare”.
- **Concert sold out:** verde, fără alertă și fără propunere de postare (butonul rămâne disponibil manual).
- **Concert trecut:** devine „jucat”; vânzările nu se mai urmăresc.
- **Teaserul lipsește și nu se poate genera** (fără materiale cu consimțământ): propunerea de postare folosește doar text, cu nota „fără teaser”.

## 17. Ce nu intră

Postarea automată pe rețele sociale, campanii plătite, integrarea live cu platforme de ticketing, prețuri dinamice.

## 18. Riscuri

| Risc | Răspuns |
|---|---|
| Curba de vânzare așteptată e prea simplă | etichetată ca estimare; configurabilă în `sales_curve` |
| LLM-ul propune un setlist care nu respectă regulile | verificarea în cod, reîncercarea și varianta pe reguli |
| Propunerile bazate pe un singur concert sunt fragile | baza de date afișată clar; recalcul după fiecare concert |
| Fără rețea, harta nu se încarcă | harta SVG offline (P0) |

## 19. Întrebări deschise

1. Pragurile de culoare (0,95 / 0,85) și pragul galben al alertei (1,15 × break-even) se confirmă cu cineva care a vândut bilete la concerte.
