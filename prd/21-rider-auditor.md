# TourMind · PRD 21 · Rider Auditor

Rider-ul tehnic al trupei comparat cu echipamentul sălii, din timp.

| | |
|---|---|
| **Responsabil** | T2 |
| **Prioritate** | must have |
| **Depinde de** | [02](02-date-comune.md) (`riders`, `rider_items`, `rider_audits`, `rider_checks`, `rider_emails`, `venues`, `venue_equipment`, `documents`) |
| **Folosit de** | [22](22-crew-copilot.md) (riscurile ajung în răspunsurile echipei) · [20](20-show-report.md) (verificările roșii nerezolvate, P1) · [24](24-tour-planner.md) (verificarea unei săli înainte de alegere) |
| **Teste** | [T21](../teste/T21-rider-auditor.md) |

## 1. Scop

Trupa încarcă rider-ul tehnic o singură dată pe turneu. Pentru fiecare concert, agentul compară cerințele cu echipamentul sălii și arată pe un plan al scenei ce e în regulă (verde), ce trebuie confirmat (galben) și ce lipsește (roșu). Tour managerul primește și un email gata scris către sală. Problemele se rezolvă cu săptămâni înainte, nu la soundcheck.

## 2. Utilizatori

- **Tour managerul** încarcă rider-ul, pornește verificarea, editează și trimite emailul.
- **Echipa tehnică** și **artistul** văd rezultatul ([01 §4](01-roluri-si-acces.md)).

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| rider-ul în PDF, generat din calculator | `rider_items`: cerințele structurate |
| fișa sălii structurată (`venues`, `venue_equipment`) | `rider_audits` + `rider_checks`: verde / galben / roșu, cu motiv |
| `contracts/data/equipment_aliases.json`, `equipment_equivalents.json` | planul de scenă (`rider_audits.stage_plot`) |
| concertul (data, sala, contactul de producție) | `rider_emails`: emailul către sală |

## 4. Categoriile de echipament

Aceleași valori în `rider_items.category` și `venue_equipment.category`:

| Categorie | Exemple | Se compară |
|---|---|---|
| `mic` | Shure SM58, Beta 91A, KSM9 | model și cantitate |
| `di` | DI activ, DI pasiv | cantitate |
| `monitor` | wedge, sidefill | cantitate |
| `iem` | sisteme in-ear | cantitate (de obicei aduse de trupă) |
| `backline` | amplificatoare, set de tobe | model și cantitate |
| `riser` | praticabil pentru tobe | dimensiuni (`spec` din rider față de `spec` din fișa sălii) |
| `stage` | suprafața scenei | lățime × adâncime (`spec` din rider față de `venues.stage_width_m`, `stage_depth_m`) |
| `power` | circuite 32 A CEE | număr de circuite (față de `venues.power_32a_circuits`) |
| `foh` | consolă, sistem de sunet | model (P1) |
| `lighting` | cerințe de lumini | număr (P1) |
| `hospitality` | catering, cabine | nu se compară (P2) |
| `other` | orice altceva | listat, fără comparație |

Cerințele din `hospitality` și `other` (și din `foh` și `lighting`, până la RID-13) apar în lista rider-ului, dar nu primesc verificare: nu intră în `rider_checks` și nici în totaluri.

## 5. Fluxul

### 5.1 Extragerea (job `rider_extract`, la încărcarea rider-ului)

1. **pdfplumber**, pe fiecare pagină: `extract_tables()` (strategia pe linii, apoi pe text dacă nu găsește tabele) și `extract_text()`. Fiecare rând de tabel și fiecare bucată de text își păstrează pagina.
2. **Detectarea PDF-urilor scanate:** dacă tot documentul are sub 200 de caractere de text, extragerea se oprește cu eroarea `scanned_pdf` și mesajul „Rider-ul pare scanat. Pentru moment funcționează doar PDF-uri generate din calculator.” (OCR printr-un LLM cu imagine e pentru viitor).
3. **Structurarea:** LLM-ul primește tabelele și textul și returnează lista de cerințe după `contracts/json/rider_requirements.schema.json`:

```json
{ "requirements": [
  { "category": "mic", "item": "Shure KSM9", "qty": 1, "channel": "12", "notes": "voce principală", "brought_by_band": false, "source_page": 3 },
  { "category": "di", "item": "DI activ", "qty": 6, "channel": "8-10, 15-16", "brought_by_band": false, "source_page": 3 },
  { "category": "monitor", "item": "wedge", "qty": 5, "brought_by_band": false, "source_page": 4 },
  { "category": "iem", "item": "sistem in-ear", "qty": 1, "brought_by_band": true, "source_page": 4 },
  { "category": "power", "item": "32A CEE", "qty": 3, "notes": "stage left", "brought_by_band": false, "source_page": 5 },
  { "category": "riser", "item": "praticabil", "qty": 1, "spec": { "min_w_m": 2, "min_d_m": 2 }, "brought_by_band": false, "source_page": 5 },
  { "category": "stage", "item": "suprafață scenă", "qty": 1, "spec": { "min_w_m": 10, "min_d_m": 6 }, "brought_by_band": false, "source_page": 5 }
] }
```

4. **Verificarea extragerii (cod):** canalele acoperite de cerințele extrase (de exemplu „9–10” = 2 canale) trebuie să fie exact canalele numerotate din tabelul input list: de la 1 la ultimul, fără goluri și fără dubluri. Rezultatul se afișează: „Am extras canalele 1–16 din tabelul de pe pagina 3”. Dacă lipsesc canale sau apar de două ori, avertismentul le numește.
5. Numele se normalizează cu `equipment_aliases.json` (litere mici, fără spații și cratime, sinonime: „monitor de scenă” = „floor monitor” = „wedge”) și se salvează în `rider_items.item_normalized`.
6. **Unirea (cod):** cerințele cu aceeași categorie și același `item_normalized` devin una singură: cantitățile se adună, canalele se concatenează. De exemplu, cele 5 DI-uri din input list și DI-ul de rezervă cerut în text devin „DI activ × 6”.

### 5.2 Comparația (job `rider_audit`, pentru un concert)

Comparația e făcută de **cod**, cu reguli, nu de LLM. Regulile se aplică în ordine; prima care se potrivește decide:

| Situație | Rezultat |
|---|---|
| `brought_by_band = true` | verde, cu nota „adus de trupă” |
| sala are același echipament, în cantitate suficientă | verde |
| sala are un echivalent din `equipment_equivalents.json` (de exemplu Beta 58A pentru KSM9) | galben: „echivalent, de confirmat” |
| lipsesc bucăți din categoria `di` (ușor de adus de trupă) | galben: „lipsesc {n}, se pot aduce de trupă” |
| fișa sălii nu spune nimic despre categoria respectivă | galben: „fișa sălii nu menționează, de confirmat” |
| sala nu are echipamentul sau are prea puțin (monitoare, circuite de curent, microfoane fără echivalent) | roșu |
| scena sau praticabilul sunt mai mici decât dimensiunile din `spec` | roșu |

Pentru numele pe care nu le recunoaște nici lista de sinonime, nici cea de echivalențe, LLM-ul poate propune o potrivire, cu justificare. **O potrivire propusă de LLM dă cel mult galben, niciodată verde.**

Fiecare cerință verificabilă devine un rând în `rider_checks` (`status`, `venue_value`, `reason`). Totalurile intră în `rider_audits.counts`.

### 5.3 Planul de scenă

Generat din cerințe, după `contracts/json/stage_plot.schema.json`, și desenat ca SVG în frontend:

```json
{ "stage": { "width_m": 12, "depth_m": 7 },
  "elements": [
    { "id": "drums", "kind": "drums", "label": "Tobe (praticabil 2×2 m)", "x_m": 6.0, "y_m": 5.2, "status": "green", "check_ids": ["…"] },
    { "id": "mon5", "kind": "monitor", "label": "Monitor 5", "x_m": 6.0, "y_m": 3.9, "status": "red", "check_ids": ["…"] },
    { "id": "power-sl", "kind": "power", "label": "32 A · stânga scenei", "x_m": 0.6, "y_m": 6.3, "status": "red", "check_ids": ["…"] }
  ] }
```

- Pozițiile vin dintr-un șablon pentru formația standard (y = 0 e marginea dinspre public; x = 0 e stânga scenei, din perspectiva muzicienilor): tobe la mijloc, în spate, pe praticabil; clape în stânga-spate; bas în stânga; voce la mijloc, în față; chitară în dreapta; câte un monitor în fața fiecărui muzician; distribuția de curent pe partea indicată în rider.
- Fiecare element ia culoarea cea mai gravă dintre verificările legate de el. Click pe element → verificările lui.

### 5.4 Emailul către sală

- LLM-ul scrie emailul din lista structurată: salut, ce ne lipsește (roșu), ce trebuie confirmat (galben), ce aduce trupa, cererea de confirmare până la **data concertului minus 7 zile**, semnătura tour managerului. Limba: `venues.language`. Subiect: „{artist} · {oraș}, {dată}: confirmări tehnice”.
- **Verificare:** fiecare element roșu și galben trebuie să apară în text (codul caută etichetele). Dacă lipsește vreunul, se folosește un șablon fix, completat din listă.
- **Butoane:** „Copiază” (în clipboard) și „Deschide în email” (`mailto:` cu destinatarul `production_contact_email`, subiectul și textul). Dacă link-ul codificat depășește 1.800 de caractere, rămâne doar „Copiază”, cu mesajul „Textul e prea lung pentru deschiderea directă”.
- Emailul nu se trimite automat. Statusul (`copied` / `opened_mailto`) se salvează.

## 6. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| RID-01 | Încărcarea rider-ului PDF și extragerea cu pdfplumber (tabele + text, cu pagina) | P0 |
| RID-02 | Structurarea cu LLM, validată cu schema | P0 |
| RID-03 | Verificarea extragerii (canalele din input list) și mesajul pentru PDF scanat | P0 |
| RID-04 | Normalizarea numelor cu lista de sinonime | P0 |
| RID-05 | Comparația pe reguli din §5.2, cu motiv pe fiecare rând | P0 |
| RID-06 | Lista de verificări grupată pe roșu / galben / verde | P0 |
| RID-07 | Emailul către sală, cu verificarea elementelor, „Copiază” și „Deschide în email” | P0 |
| RID-08 | Planul de scenă colorat | P0 |
| RID-09 | Potrivirile propuse de LLM pentru nume necunoscute, limitate la galben | P1 |
| RID-10 | Editarea cerințelor extrase de către tour manager, înainte de verificare | P1 |
| RID-11 | Marcarea unei verificări ca rezolvată, cu notă (`rider_checks.resolved_at`) | P1 |
| RID-12 | Reverificare automată când se schimbă rider-ul sau fișa sălii | P1 |
| RID-13 | Comparația pentru `foh` și `lighting` | P1 |
| RID-14 | Verificarea cerințelor de hospitality | P2 |
| RID-15 | OCR pentru ridere scanate, printr-un LLM cu imagine | P2 |

## 7. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/tours/{tour_id}/riders` | tour manager | încarcă PDF-ul (document + rider), pornește `rider_extract` |
| GET | `/api/riders/{rider_id}` | tour manager, artist, crew | cerințele extrase și verificarea extragerii |
| PATCH | `/api/rider-items/{item_id}` | tour manager | corectează o cerință (P1) |
| POST | `/api/concerts/{concert_id}/rider-audits` | tour manager | `{rider_id, venue_id?}` → `rider_audit`; `venue_id` verifică altă sală decât cea a concertului (din Tour Planner) |
| GET | `/api/rider-audits/{audit_id}` | tour manager, artist, crew | verificările, totalurile, planul de scenă, emailul |
| PATCH | `/api/rider-checks/{check_id}` | tour manager | `{resolved, note}` (P1) |
| PATCH | `/api/rider-emails/{email_id}` | tour manager | `{body, status}` |

## 8. Interfață

- **Rider-ul turneului:** încărcarea, rezumatul extragerii („24 de cerințe; canalele 1–16, din tabelul de pe pagina 3”), lista cerințelor pe categorii, cu pagina sursă (editabile, P1).
- **Verificarea pentru un concert:** alegi concertul (sala vine din el) → „Verifică”. Rezultatul are trei zone:
  - stânga: planul de scenă colorat, cu legendă;
  - mijloc: verificările grupate (roșu sus), fiecare cu motivul și valoarea din fișa sălii;
  - dreapta: emailul, editabil, cu „Copiază” și „Deschide în email”.
- Sus, un rezumat: „2 probleme grave, 2 de confirmat, 20 în regulă”.
- Echipa și artistul văd aceeași pagină, fără editare.

## 9. Criterii de acceptare

- [ ] Din rider-ul de test se extrag toate cele 24 de cerințe din `expected/rider_items.json`, inclusiv canalele 1–16 din input list.
- [ ] Pentru fiecare dintre cele 4 săli de test, toate nepotrivirile introduse intenționat sunt găsite, cu culoarea din `expected/rider_{venue_ref}.json` ([02 §6.4](02-date-comune.md)).
- [ ] Niciun element pe care sala îl are în cantitate suficientă nu e marcat roșu.
- [ ] Pentru Hala Someș: 20 verzi, 2 roșii (alimentarea: 3 circuite de 32 A față de 2; monitoarele: 5 față de 4) și 2 galbene (microfonul vocii: Beta 58A în loc de KSM9; DI-urile: 6 față de 4), ca în studiul de caz. Pe planul de scenă, monitorul 5 și circuitul din stânga sunt roșii.
- [ ] Emailul conține fiecare element roșu și galben; „Deschide în email” deschide clientul de email cu destinatarul, subiectul și textul corecte.
- [ ] Elementele roșii din planul de scenă corespund verificărilor roșii.
- [ ] Un PDF scanat primește mesajul `scanned_pdf`, fără cerințe inventate.
- [ ] Verificarea completă (extragere + comparație + email) durează cel mult 60 s.

## 10. Cazuri limită

- **Rider fără input list ca tabel:** cerințele vin din text; verificarea extragerii arată „nu am găsit un tabel de canale”.
- **Mai multe versiuni de rider:** verificarea folosește ultima versiune; cele vechi rămân în istoric.
- **Sala nu are fișă tehnică:** totul e galben („fișa sălii lipsește”), iar emailul cere fișa tehnică.
- **Cantități scrise în cuvinte sau ca interval** („2–3 monitoare”): LLM-ul ia valoarea maximă și notează intervalul.

## 11. Ce nu intră

OCR (viitor), analiza planului de lumini, verificarea hospitality (P2), trimiterea automată a emailului, negocierea cu sala.

## 12. Riscuri

| Risc | Răspuns |
|---|---|
| Tabelele se extrag prost | strategia pe text din pdfplumber + verificarea canalelor + editarea manuală (P1) |
| LLM-ul clasifică greșit o cerință | schema strictă; comparația e pe reguli; tour managerul vede pagina sursă |
| Echivalențele sunt subiective | o echivalență dă mereu galben, deci decizia rămâne la om |

## 13. Întrebări deschise

1. Cine verifică lista de echivalențe (`equipment_equivalents.json`)? Propunere: N1 o scrie cu ajutorul unui LLM, iar dacă există un inginer de sunet disponibil, o validează.
