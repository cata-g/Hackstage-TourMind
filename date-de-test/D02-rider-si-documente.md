# TourMind · Date de test · D02 · Rider-ul, fișele sălilor și documentele

| | |
|---|---|
| **Responsabil** | N1 (T2 verifică sinonimele și echivalențele) |
| **Fișiere** | `docs/*`, `expected/rider_items.json`, `expected/rider_{venue_ref}.json`, `contracts/data/equipment_*.json` |
| **Teste** | [T21](../teste/T21-rider-auditor.md), [T22](../teste/T22-crew-copilot.md), [T01](../teste/T01-roluri-si-acces.md) |

## 1. Rider-ul (`docs/rider_artistx_2027.pdf`)

PDF generat dintr-un editor de documente (text selectabil, tabele reale), A4, 6 pagini, **în engleză**, cum sunt de obicei riderele tehnice. Rider-ul nu are secțiuni de FOH, lumini sau hospitality: acestea nu se verifică în P0 ([21 §4](../prd/21-rider-auditor.md)).

| Pagina | Conținut |
|---|---|
| 1 | Coperta: „Artist X · Technical Rider 2027 · Ecou Tour”; contactele tour managerului și ale inginerului de sunet (nume fictive). Fără cerințe |
| 2 | „5 musicians: lead vocal, guitar, bass, keys, drums. The band supplies the items marked «band supplies» in this rider and the backline listed on page 6.” |
| 3 | Input list (tabelul de mai jos), apoi, sub tabel: „Please provide 1 spare active DI.” |
| 4 | „Monitoring: 5 × wedge monitors on 5 separate mixes. 2 × sidefill. 1 × drum fill. In-ear system (2 stereo mixes): band supplies.” |
| 5 | „Stage: min. 10m x 6m. Drum riser: min. 2m x 2m, 40 cm high. Power: 3x 32A CEE on stage left.” |
| 6 | Planul de scenă (desen) și tabelul „Backline – band supplies” (mai jos) |

**Input list (pagina 3)**

| Ch | Source | Mic / DI | Notes |
|---|---|---|---|
| 1 | Kick | Shure Beta 91A | |
| 2 | Snare | Shure SM57 | |
| 3 | Hi-hat | Shure SM81 | band supplies |
| 4–5 | Tom 1, Tom 2 | 2 × Shure SM57 | |
| 6–7 | Overhead L/R | 2 × Shure SM81 | band supplies |
| 8 | Bass | Active DI | |
| 9–10 | Keys L/R | 2 × Active DI | |
| 11 | Guitar | Shure SM57 | |
| 12 | Lead vocal | Shure KSM9 | short boom |
| 13–14 | Backing vocals | 2 × Shure SM58 | |
| 15–16 | Playback L/R | 2 × Active DI | |

Rândul 12 devine, la indexare, fragmentul „Ch 12 · Lead vocal · Shure KSM9 · short boom” ([22 §5](../prd/22-crew-copilot.md)).

**Backline (pagina 6), adus de trupă:** 1. set de tobe Yamaha Recording Custom (kick 22″, tom-uri 12″ și 16″, snare 14″) · 2. cinele și hardware de tobe · 3. scaun de tobe · 4. amplificator de chitară Fender Twin Reverb · 5. pedalboard de chitară · 6. amplificator de bas Ampeg SVT-CL · 7. cabinet de bas Ampeg SVT-810E · 8. claviatură Nord Stage 3 · 9. sintetizator Moog Sub 37 · 10. 2 × stativ de claviatură K&M · 11. laptop de playback cu interfață audio RME.

**Varianta scanată (`docs/rider_scanat.pdf`):** același rider, tipărit și scanat ca imagine, fără strat de text. Trebuie să dea eroarea `scanned_pdf`.

## 2. Cerințele așteptate (`expected/rider_items.json`)

24 de cerințe, după unirea pe categorie și nume normalizat ([21 §5.1](../prd/21-rider-auditor.md)):

| # | Categorie | `item_normalized` | Cant. | Canale | Adus de trupă | `spec` | Pagina |
|---|---|---|---|---|---|---|---|
| R01 | `mic` | `shurebeta91a` | 1 | 1 | nu | – | 3 |
| R02 | `mic` | `shuresm57` | 4 | 2, 4-5, 11 | nu | – | 3 |
| R03 | `mic` | `shuresm81` | 3 | 3, 6-7 | da | – | 3 |
| R04 | `di` | `diactiv` | 6 | 8-10, 15-16 (+1 de rezervă) | nu | – | 3 |
| R05 | `mic` | `shureksm9` | 1 | 12 | nu | – | 3 |
| R06 | `mic` | `shuresm58` | 2 | 13-14 | nu | – | 3 |
| R07 | `monitor` | `wedge` | 5 | – | nu | – | 4 |
| R08 | `monitor` | `sidefill` | 2 | – | nu | – | 4 |
| R09 | `monitor` | `drumfill` | 1 | – | nu | – | 4 |
| R10 | `iem` | `iem` | 1 | – | da | – | 4 |
| R11 | `stage` | `scena` | 1 | – | nu | `{"min_w_m":10,"min_d_m":6}` | 5 |
| R12 | `riser` | `praticabil` | 1 | – | nu | `{"min_w_m":2,"min_d_m":2}` | 5 |
| R13 | `power` | `32acee` | 3 | – | nu | – (nota „stage left”) | 5 |
| R14–R24 | `backline` | cele 11 elemente de pe pagina 6 | 1 (stativele: 2) | – | da | – | 6 |

**Regula de potrivire în test:** R01–R13 se potrivesc exact pe categorie, `item_normalized`, cantitate și canale. Pentru backline se verifică doar că sunt 11 cerințe `backline`, toate cu `brought_by_band = true`, pentru că numele lor pot fi scrise în mai multe feluri.

## 3. Fișele sălilor (`docs/fisa_{venue_ref}.pdf`)

Câte un PDF de 2 pagini pentru fiecare dintre cele 4 săli, în engleză, cu **exact** valorile din [D01 §2](D01-turneu-sali-bilete.md) (sursa e fișa JSON):

- **Pagina 1:** numele și orașul, capacitatea, scena („Stage: 12 m x 7 m”), alimentarea („Power: 2 x 32A CEE, stage left”) și „Production contact: {nume}, +40 7xx xxx xxx, {email}”.
- **Pagina 2:** tabelul echipamentului (categorie, element, cantitate, dimensiunile praticabilului).
- Fișele **nu conțin regulile sălii**: acestea vin din `rules_text` și se indexează separat.
- Fișa Clubului Bega nu pomenește deloc alimentarea; fișa Sălii Copou nu pomenește praticabilul.

## 4. Rezultatele așteptate (`expected/rider_{venue_ref}.json`)

Format:

```json
{ "venue": "hala-somes", "counts": { "green": 20, "yellow": 2, "red": 2 },
  "non_green": [
    { "item_normalized": "32acee", "status": "red", "rider_qty": 3, "venue_qty": 2 },
    { "item_normalized": "wedge", "status": "red", "rider_qty": 5, "venue_qty": 4 },
    { "item_normalized": "diactiv", "status": "yellow", "rider_qty": 6, "venue_qty": 4, "reason_contains": "se pot aduce" },
    { "item_normalized": "shureksm9", "status": "yellow", "venue_item": "shurebeta58a", "reason_contains": "echivalent" } ],
  "stage_plot": { "red": ["mon5", "power-sl"], "yellow": ["vox", "bass", "keys", "playback"] } }
```

| Sala | Verzi | Galbene | Roșii | Cerințele care nu sunt verzi | Pe planul de scenă |
|---|---|---|---|---|---|
| Hala Someș | 20 | 2 | 2 | roșu: 32 A (3 față de 2), wedge (5 față de 4) · galben: DI activ (6 față de 4, „lipsesc 2, se pot aduce de trupă”), KSM9 („echivalent, de confirmat”: Beta 58A) | roșu: `mon5`, `power-sl` · galben: `vox` și elementele cu DI (`bass`, `keys`, `playback`) |
| Sala Copou | 22 | 1 | 1 | roșu: sidefill (2 față de 0) · galben: praticabil („fișa sălii nu menționează”) | roșu: `sidefill-l`, `sidefill-r` · galben: `drums` |
| Arena Tâmpa | 22 | 1 | 1 | roșu: drum fill (1 față de 0) · galben: KSM9 (echivalent Beta 58A) | roșu: `drumfill` · galben: `vox` |
| Clubul Bega | 21 | 1 | 2 | roșu: scena (9 × 5 față de minimum 10 × 6), praticabil (2 × 1,5 față de minimum 2 × 2) · galben: 32 A („fișa sălii nu menționează”) | roșu: `stage`, `drums` · galben: `power-sl` |

Identificatorii elementelor din planul de scenă vin din șablonul formației standard ([21 §5.3](../prd/21-rider-auditor.md)): `drums` (pe praticabil), `bass`, `guitar`, `keys`, `playback`, `vox`, `bv`, `mon1`–`mon5`, `sidefill-l`, `sidefill-r`, `drumfill`, `power-sl`, `stage` (conturul scenei).

## 5. Răspunsul sălii (`docs/raspuns_hala_somes.md`)

Se încarcă de tour manager ca document `other`, legat de sala `hala-somes` și de concertul `ecou-cluj`, vizibilitate `team`, titlul „Răspuns Hala Someș”. Textul exact:

```
De la: Mihai P. <productie@exemplu.ro>
Către: tour managerul Artist X
Data: 9 februarie 2027
Subiect: Re: Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice

Bună ziua,

Recapitulez ce am stabilit la telefon pentru 27 februarie:
- al treilea circuit de 32 A pe stânga scenei îl aducem în ziua concertului, de la un generator închiriat;
- monitorul wedge în plus îl închiriem noi;
- cele 2 DI-uri care lipsesc le aduceți voi.

Avem doar Beta 58A pentru voce; solistul a confirmat că e în regulă.

Mulțumesc,
Mihai P.
Producție, Hala Someș
```

Textul nu pomenește parcarea: întrebarea despre parcarea autocarului trebuie să rămână fără răspuns ([D03 §2](D03-crew-copilot.md)).

## 6. Contractul demonstrativ (`docs/contract_hala_somes.pdf`)

2 pagini, în română, document `contract`, concertul `ecou-cluj`, vizibilitate **`managers`**. Pe fiecare pagină scrie „DOCUMENT DEMONSTRATIV, FĂRĂ VALOARE JURIDICĂ”. Conține:

- titlul: „Contract de prestări servicii artistice nr. 14/2027”;
- părțile: organizatorul fictiv „Evenimente Someș SRL” și Artist X, prin managementul trupei;
- obiectul: concertul de la Hala Someș, 27 februarie 2027, ora 21:00, cu durata de cel puțin 75 de minute;
- **onorariul: „40.000 RON + TVA”**, plătit 50% la semnare și 50% în ziua concertului;
- anularea: cu cel puțin 30 de zile înainte, fără penalități.

## 7. Sinonime și echivalențe (`contracts/data/`)

**Normalizarea:** litere mici, fără diacritice, fără spații și cratime; apoi, dacă rezultatul apare în lista de sinonime, se înlocuiește cu cheia ei.

`equipment_aliases.json` (cheie → variante):

| Cheie | Variante |
|---|---|
| `shurebeta91a` | Beta 91A, Shure Beta-91A |
| `shuresm57` | SM57, SM-57, Shure SM 57 |
| `shuresm58` | SM58, SM-58, Shure SM 58 |
| `shuresm81` | SM81, SM-81 |
| `shureksm9` | KSM9, KSM-9 |
| `shurebeta58a` | Beta 58A, Beta58 |
| `diactiv` | Active DI, DI activ, DI activă, active DI box |
| `dipasiv` | Passive DI, DI pasiv |
| `wedge` | wedge monitor, floor monitor, monitor de scenă, monitor wedge |
| `sidefill` | side fill, side-fill |
| `drumfill` | drum fill, drum-fill |
| `iem` | in-ear system, in-ear monitoring, sistem in-ear, IEM |
| `praticabil` | drum riser, riser, praticabil tobe |
| `scena` | stage, suprafață scenă, scenă |
| `32acee` | 32A CEE, CEE 32A, 32 A, 3-phase 32A |

`equipment_equivalents.json` (ce element al sălii e acceptat, ca galben, în locul celui cerut):

```json
{ "shureksm9": ["shurebeta58a"], "shurebeta91a": ["shurebeta52a"] }
```
