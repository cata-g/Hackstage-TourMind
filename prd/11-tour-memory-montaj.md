# TourMind · PRD 11 · Tour Memory · montaj

De la materialele analizate până la clipul personal, aftermovie, teaser, reels și carusel.

| | |
|---|---|
| **Responsabil** | T1 |
| **Prioritate** | must have |
| **Depinde de** | [10](10-tour-memory-ingest.md) (materiale plasate și analizate, reacții) · [01](01-roluri-si-acces.md) (consimțământ, aprobări) · [02](02-date-comune.md) (`edl`, `renders`, `jobs`, `tours`) |
| **Folosit de** | [20](20-show-report.md) (clipurile momentelor de vârf) · [23](23-tour-radar.md) (teaserul pentru orașul următor) |
| **Teste** | [T11](../teste/T11-tour-memory-montaj.md) |

## 1. Scop

Același pipeline rulează în două momente. **Momentul 1:** fanul apasă „Gata, fă-mi clipul” și primește în câteva minute un clip personal și un poster, făcute din materialele lui și completate cu unghiuri de la alți fani. **Momentul 2:** tour managerul generează, cu toate materialele serii, aftermovie-ul, teaserul pentru orașul următor, reels pe refrene și un carusel de poze. Footage-ul rămâne real: se taie, se încadrează, se corectează culoarea și se montează pe ritm, dar nu se generează nimic peste el.

## 2. Rezultatele

| Rezultat | `renders.kind` | Mod | Format | Durată | Sunet | Aprobare | Prioritate |
|---|---|---|---|---|---|---|---|
| Clip personal | `personal_clip` | `fan` | 1080×1920, 30 fps, H.264 + AAC | 30–60 s | live (§9) | nu, e privat | P0 |
| Poster personal | `poster` | `fan` | 1080×1350, JPG | – | – | nu, e privat | P0 |
| Aftermovie | `aftermovie` | `tour` | 1920×1080, 30 fps | 150–210 s | coloană sonoră (§9) | da | P0 |
| Teaser pentru orașul următor | `teaser` | `tour` | 1080×1920 | 15 s (până la 30 s în varianta lungă) | live (§9); coloană sonoră în varianta lungă | da, împreună cu postarea ([23](23-tour-radar.md)) | P0 |
| Reels pe refrene | `reel` | `tour` | 1080×1920 | 15–30 s fiecare, cel mult 6 | live | da | P1 |
| Carusel | `carousel_image` | `tour` | 10 imagini 1080×1350 | – | – | da | P1 |

## 3. Declanșarea

- **Clipul personal** (job `montage_fan`): butonul „Gata, fă-mi clipul” de pe pagina fanului. Jobul așteaptă terminarea procesării fișierelor fanului (cel mult 10 minute), apoi folosește ce s-a plasat. Fanul poate apăsa din nou după ce încarcă alte fișiere; versiunea nouă o înlocuiește pe cea veche.
- **Rezultatele oficiale** (job `montage_tour`): tour managerul bifează ce vrea (aftermovie, teaser, reels, carusel) și apasă „Generează”. Înainte de montaj se recalculează reacția ([10 §10](10-tour-memory-ingest.md)). Pentru teaser, concertul promovat (`target_concert_id`) e implicit următorul concert viitor al turneului, după data curentă; din Tour Radar se trimite explicit ([23 §9](23-tour-radar.md)).

## 4. Graful de montaj (LangGraph)

**Starea:** `concert_id`, `mode`, `kind`, `fan_id`, `target` (rezoluție, fps, durată minimă și maximă), `audio_plan`, `segment`, `slots`, `candidates`, `assignments`, `validation`, `attempts`, `fallback_used`, `edl_id`, `render_id`.

**Nodurile, în ordine:**

1. `load_context`: concertul, turneul, asset-urile, analiza pieselor, reacțiile.
2. `select_segment`: ce porțiune de timp intră în rezultat (§5).
3. `plan_audio`: de unde vine sunetul (§9).
4. `build_slots`: grila de tăieturi pe beat-urile sunetului ales (§5.5).
5. `gather_candidates`: cadrele posibile pentru fiecare slot, cu scor (§6).
6. `director`: LLM-ul alege câte un cadru pe slot (§7).
7. `validate`: regulile din §7.4. La eroare: o singură reîncercare a regizorului, cu erorile primite ca feedback; apoi `fallback_rules` (§8).
8. `build_edl`: unește sloturile consecutive cu același cadru într-un singur shot și scrie EDL-ul (`edl`, schema `contracts/json/edl.schema.json`).
9. `precut`: bucățile video tăiate din originale (§10).
10. `compose`: compoziția Remotion și randarea (§10).
11. `store_and_notify`: `renders`, previzualizarea, notificarea (§13).

Pentru rezultatele oficiale, graful rulează o dată pe fiecare rezultat cerut. Un reel sau o imagine de carusel eșuată nu le oprește pe celelalte.

## 5. Ce porțiune intră (segmentul)

### 5.1 Clipul personal

- Se iau piesele pe care fanul are clipuri plasate. Pentru fiecare segment posibil, cu durata între 30 și 60 s, aliniat la granițele de secțiune sau de măsură: `scor = Σ (reacție × calitatea maximă a cadrelor fanului)` pe ferestrele de 10 s. Segmentele care conțin un refren primesc un bonus de 20%.
- Fanul trebuie să acopere cel puțin 60% din segment cu propriile clipuri. Dacă are în total mai puțin de 30 s utilizabile, segmentul se extinde cu unghiuri de la alți fani până la 30 s, iar regula de 60% se înlocuiește cu „toate cadrele utilizabile ale fanului intră”.
- Un clip personal acoperă o singură piesă (P0). Clipul din mai multe piese e P2.

### 5.2 Reels pe refrene (P1)

Refrenele (`chorus`) se ordonează după reacția medie, cel mult unul pe piesă, primele 6. Fiecare reel are 15–30 s, aliniat la granițele refrenului (dacă refrenul e mai lung, se ia cea mai bună porțiune de 30 s, aliniată la măsuri). Refrenele acoperite de cel puțin 2 participanți au prioritate.

### 5.3 Teaserul

- **Varianta implicită, 15 s (P0):** momentul serii (vârful absolut din `reaction_timeline`, cu `n_sources ≥ 3`) din 2–3 unghiuri diferite, 12 s în total (4–6 s pe unghi), plus un card final de 3 s. Cadrele au reacție peste 0,9, sincronizare sigură și imagine clară (ca în studiul de caz: clipul Anei, apoi alte unghiuri din refrenul piesei „Ecou”).
- **Varianta lungă, până la 30 s (P1):** după momentul serii se adaugă 2–3 vârfuri din alte piese, la cel puțin 30 s distanță unul de altul, câte 4–6 s, ordonate crescător după reacție, cu momentul serii la final.
- **Cardul final:** orașul și data concertului promovat, și „Bilete: {link sau «în bio»}”. Pentru ultimul concert al turneului, cardul spune „Mulțumim, {oraș}!”.

Teaserul se face din materialele **concertului sursă** (cel mai recent concert jucat, cu materiale cu consimțământ opțional) și promovează concertul `target_concert_id`. La demo, concertul sursă e concertul live, pentru că datele demonstrative de la Cluj nu au clipuri ([02 §5.6](02-date-comune.md)).

### 5.4 Aftermovie-ul

Coloana sonoră e piesa `tours.aftermovie_song_id`, tăiată de la început până la o graniță de secțiune între 150 și 210 s, cu fade-out de 1 s. Imaginea urmează secțiunile coloanei sonore:

| Secțiunea coloanei sonore | Ce cadre se caută |
|---|---|
| intro | scena văzută larg, sala care se umple |
| strofă | trupa de aproape și publicul |
| refren | momentele cu reacția cea mai mare, publicul care cântă |
| bridge | momente mai calme: lumini, lanterne de telefon |
| ultimul refren | momentul serii (vârful absolut) |
| outro | scena largă, cardul final cu turneul și următoarele concerte |

Cadrele vin din cel puțin 6 piese diferite, dacă există.

### 5.5 Grila de sloturi

Tăieturile cad pe downbeat-uri. Lungimea implicită a unui slot depinde de secțiune: refren 1–2 măsuri · strofă 2–4 măsuri · intro și outro 4 măsuri · poze 1 măsură (în refren, „photo dump”: o poză pe bătaie, P1). Sloturile consecutive cu același cadru devin un singur shot mai lung, așa că regizorul poate face și cadre lungi.

## 6. Candidații

**Filtre (toate obligatorii):**

- `hidden = false`;
- clipuri `placed`, cu `sync_confidence ≥ 0,6`;
- poze `placed`, cu `sync_confidence ≥ 0,5`; pozele fotografului (`source = 'pro'`) intră și neplasate, dar doar în aftermovie, varianta lungă a teaserului și carusel, unde momentul exact nu contează;
- **consimțământ:** în modul `tour`, doar materiale cu `consent_promo = true`. În modul `fan`, materialele fanului însuși plus materialele altora doar cu `consent_promo = true` ([01 §5](01-roluri-si-acces.md));
- `quality ≥ 0,35`.

**Ce poate intra într-un slot:**

- **Rezultate cu sunet live** (clip personal, reels, teaserul în varianta implicită): doar clipuri care acoperă complet intervalul `concert_t` al slotului. Imaginea și sunetul sunt din același moment: e un montaj multicam. `src_in_s = concert_t_start_slot − concert_offset_s`.
- **Poze în clipul personal:** doar pozele fanului, din același concert, cel mult 20% din durată.
- **Rezultate cu coloană sonoră** (aftermovie, varianta lungă a teaserului): orice fereastră video plasată, cu durată continuă cel puțin cât slotul, plus poze (cel mult 30% din durată).

**Scorul unui candidat:**

`scor = 0,5 · quality + 0,3 · reacția la momentul lui + 0,2 · potrivirea cu secțiunea`, plus bonusuri: +0,10 pentru `source = 'pro'` pe cadre de scenă (`stage_wide`, `stage_close`) · +0,15 pentru materialele fanului în modul `fan`.

| Secțiune | Cadre potrivite (potrivire 1,0 / 0,8 / 0,6) |
|---|---|
| intro | `stage_wide` / `crowd` / – |
| strofă | `stage_close` / `crowd` / `stage_wide` |
| refren | `crowd_singing` / `crowd` / `stage_wide` |
| bridge | `stage_close` / `other` (lumini) / `crowd` |
| outro | `stage_wide` / `crowd` / – |

Fără `shot_type` (dacă analiza P1 lipsește), potrivirea e 0,5 pentru toate cadrele. Regizorul primește primii 5 candidați pe slot.

## 7. Regizorul (LLM)

### 7.1 Ce primește (`contracts/json/director_input.schema.json`)

```json
{
  "mode": "fan", "output": "personal_clip",
  "rules": { "own_share_min": 0.6, "max_uses_per_media": 3, "photo_share_max": 0.2 },
  "audio": { "kind": "live", "song": "Ecou", "bpm": 124 },
  "slots": [
    { "slot": 0, "section": "chorus", "beats": 4, "concert_t": [2712.0, 2713.9] },
    { "slot": 1, "section": "chorus", "beats": 4, "concert_t": [2713.9, 2715.8] }
  ],
  "candidates": {
    "0": [ { "cand": "c1", "media": "m17", "type": "video", "own": true,  "shot": "crowd_singing", "quality": 0.82, "reaction": 0.91, "source": "fan" },
           { "cand": "c2", "media": "m244", "type": "video", "own": false, "shot": "stage_wide",    "quality": 0.77, "reaction": 0.91, "source": "pro" } ]
  }
}
```

LLM-ul nu vede video și nu primește nume de oameni, doar ID-uri.

### 7.2 Ce returnează (`contracts/json/director_output.schema.json`)

```json
{ "assignments": [ { "slot": 0, "cand": "c1", "effect": "none" },
                   { "slot": 1, "cand": "c2", "effect": "zoom_in" } ],
  "notes": "Deschid cu Ana în refren, apoi scena largă pe drop." }
```

### 7.3 Instrucțiunile regizorului (rezumat; promptul complet stă în `services/memory/prompts/director.md`, versionat)

- Alege exact un candidat pentru fiecare slot, din lista slotului.
- Respectă regulile din `rules` și ritmul secțiunilor: cadre scurte în refren, mai lungi în strofă.
- Deschide cu un cadru puternic și termină cu cel mai bun moment.
- Evită același material de mai multe ori la rând, dacă nu e o continuare a aceluiași cadru.
- Efecte permise: video `none`, `zoom_in`, `zoom_out`, `flash` (doar pe downbeat-ul unui refren); poze `ken_burns`, `photo_dump` (doar în refren). `speed_ramp` și `parallax` sunt P2.
- Răspunde doar cu JSON valid după schemă.

### 7.4 Validarea

| Regulă | Tip |
|---|---|
| V1 · fiecare slot are exact un candidat, care există în lista slotului | blocantă |
| V2 · efectul e permis pentru tipul de material și secțiune | blocantă |
| V3 · modul `fan`: materialele fanului acoperă cel puțin 60% din durată (sau toate cadrele lui utilizabile au intrat) | blocantă |
| V4 · un material apare în cel mult 3 shot-uri diferite (aftermovie: 2) | blocantă |
| V5 · aftermovie: cel puțin min(8, participanți disponibili) participanți distincți; reels: cel puțin 2 când există | blocantă |
| V6 · pozele: cel mult 20% din clipul personal, 30% din aftermovie și teaser | blocantă |
| V7 · același tip de cadru în mai mult de 3 sloturi la rând | avertisment |

O încălcare blocantă → o singură reîncercare, cu lista erorilor trimisă înapoi regizorului → dacă tot nu trece, `fallback_rules`. Raportul validării se salvează în `edl.validation`, iar `edl.fallback_used` arată ce variantă a ieșit.

## 8. Varianta pe reguli (fallback)

Programare dinamică (Viterbi) pe sloturi: se maximizează suma scorurilor candidaților, cu penalizări pentru același material în sloturi vecine (−0,3, cu excepția continuării aceluiași cadru) și același tip de cadru în sloturi vecine (−0,1). Apoi o reparare lacomă a regulilor V3–V6: se înlocuiesc candidații cu scorul cel mai mic până când regulile sunt respectate. E deterministă și rulează în sub o secundă, așa că un montaj iese mereu, chiar și fără LLM.

## 9. Sunetul

**Rezultate cu sunet live** (clip personal, reels, teaserul în varianta implicită), în ordinea preferinței:

1. înregistrarea de la mixer a concertului (P2, viitor);
2. **piesa de studio**, dacă toate clipurile din segment au `sync_method = 'audio_song'` cu `sync_confidence ≥ 0,8` (adică interpretarea urmează înregistrarea, de exemplu pe click track sau playback). E cazul la demo;
3. **cel mai bun sunet de fan**: clipul care acoperă tot segmentul, cu încrederea de sincronizare cea mai mare și cele mai puține vârfuri tăiate. Dacă niciun clip nu acoperă tot segmentul, două clipuri se leagă cu crossfade de 200 ms pe un downbeat (P1).

**Rezultate cu coloană sonoră** (aftermovie, varianta lungă a teaserului): piesa de studio `tours.aftermovie_song_id`, porțiunea aleasă în §5, cu fade in/out de 1 s. Pentru varianta lungă a teaserului: refrenul piesei, până la 30 s. Sunetul publicului peste coloana sonoră, la vârfuri, e P2.

**Pentru toate:** normalizare la −14 LUFS integrat, vârf maxim −1 dBTP.

**Drepturi:** muzica din rezultatele oficiale e muzica artistului turneului. Publicarea cere acordul artistului sau al label-ului; la demo, drepturile piesei sunt clarificate ([00 §9](00-overview.md)).

## 10. Randarea

1. **Bucățile video** (FFmpeg) se taie din **originale**, nu din proxy, cu o margine de un cadru: scalare, încadrare la formatul țintă, 30 fps, H.264 (`-preset veryfast`, CRF 18), fără sunet (sunetul vine din planul audio).
   - **9:16 din clipuri orizontale:** decupaj centrat (P0); centrat pe fețe sau pe scenă, din analiza de fețe (P1).
   - **16:9 din clipuri verticale:** clipul la mijloc, cu aceeași imagine mărită și blurată în fundal.
2. **Stabilizare** (P1): `vidstabdetect` + `vidstabtransform` pe shot-urile cu `shake > 0,5`.
3. **Culoare** (P1): `lut3d` cu LUT-ul turneului, ca toate telefoanele să arate ca aceeași campanie.
4. **Poze**, în Remotion: Ken Burns (P0: zoom de la 1,00 la 1,12 pe durata shot-ului, spre fețe dacă există), photo dump pe beat (P1), parallax 2.5D cu Depth Anything (P2). Fără image-to-video.
5. **Compoziția Remotion** primește props după `contracts/json/remotion_props.schema.json`:

```json
{ "fps": 30, "width": 1080, "height": 1920,
  "audio": { "key": "reference/…/ecou.wav", "start_s": 41.2, "duration_s": 45.0, "gain_db": -1.5 },
  "shots": [ { "kind": "video", "src_key": "renders/…/cuts/…/0.mp4", "start_frame": 0, "duration_frames": 58, "effect": "none" },
             { "kind": "photo", "src_key": "derived/…/m30.jpg", "start_frame": 58, "duration_frames": 29, "effect": "ken_burns" } ],
  "overlay": { "key": "assets/…/overlay_9x16.png" },
  "cards": { "outro": { "lines": ["Ecou · Artist X", "Cluj · 27.02.2027"], "duration_s": 2.5 } } }
```

   `renderMedia` produce MP4 H.264 + AAC. Cadrele de start se calculează din beat-urile reale ale piesei, nu dintr-un BPM fix.

   Cheile din props (`audio.key`, `src_key`, `overlay.key`) se scriu `<bucket>/<cheie>`: primul segment e bucket-ul MinIO. Audio-ul din props e deja tăiat și normalizat (§9), deci începe la 0 și are `gain_db = 0`. Cardul final stă peste ultimele `duration_s` secunde ale compoziției.
6. **Posterul:** `renderStill` cu șablonul turneului: cea mai bună poză a fanului (calitate, fețe) sau, dacă nu are poze, cel mai bun cadru din clipurile lui; plus numele turneului, orașul și data.
7. **Caruselul** (P1): primele 10 poze după calitate, cu `consent_promo`, diverse (similaritate între embedding-uri < 0,9), cu prioritate pentru `source = 'pro'`; fiecare cu un chenar discret al turneului.
8. La final: metadatele se șterg din fișiere (`-map_metadata -1`), se generează previzualizarea, se scrie rândul din `renders`, iar bucățile intermediare se șterg.

## 11. Asset-urile turneului

Pregătite **o singură dată pe turneu** de N2 (aici e permis AI-ul generativ) și încărcate în `assets/`: overlay 9:16 și 16:9 (PNG transparent, cu centrul liber), LUT `.cube`, intro de cel mult 3 s, fundalul cardului final, șablonul de poster (cu pozițiile textelor într-un JSON), fonturile. Dacă un asset lipsește, se folosește varianta neutră implicită din cod, ca randarea să nu eșueze.

## 12. Aprobare și publicare

- Clipul personal și posterul au `status = 'ready'`. Sunt private, doar pentru fan, prin link-ul lui; fanul le descarcă și le distribuie singur.
- Rezultatele oficiale apar cu `status = 'draft'` și trec prin aprobare după [01 §6](01-roluri-si-acces.md). Doar cele aprobate se pot descărca pentru publicare.
- Respingerea cere un comentariu; se poate regenera (un EDL nou, randarea veche rămâne în istoric). Regenerarea cu indicație de stil („mai energic”, „mai calm”) e P2.
- TourMind nu publică nimic automat pe rețelele sociale.

## 13. Notificări

- Pagina fanului afișează progresul în timp real (P0): „Căutăm cele mai bune momente…”, „Montăm pe ritmul piesei…”, „Aproape gata…”.
- Email cu link-ul personal, dacă fanul și-a lăsat adresa (P1): subiect „Clipul tău de la {artist} · {oraș} e gata”. La demo, prin SMTP local (de exemplu un container Mailpit).

## 14. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| TMM-01 | Jobul `montage_fan` și graful din §4 | P0 |
| TMM-02 | Clipul personal după specificația din §2 și §5.1 | P0 |
| TMM-03 | Posterul personal | P0 |
| TMM-04 | Candidații cu filtrele din §6, inclusiv consimțământul | P0 |
| TMM-05 | Regizorul LLM cu schemele din §7.1–7.2 | P0 |
| TMM-06 | Validarea din §7.4, cu o reîncercare | P0 |
| TMM-07 | Varianta pe reguli din §8 | P0 |
| TMM-08 | Planul audio din §9 (piesa de studio sau cel mai bun sunet de fan dintr-un singur clip) | P0 |
| TMM-09 | Tăierea din originale, încadrare centrată, compoziția Remotion cu overlay și card final | P0 |
| TMM-10 | Aftermovie-ul pe coloana sonoră, cu structura din §5.4 | P0 |
| TMM-11 | Teaserul în varianta implicită (15 s, momentul serii din mai multe unghiuri), cu cardul final pentru concertul promovat | P0 |
| TMM-12 | Statusurile și aprobarea rezultatelor oficiale | P0 |
| TMM-13 | Pagina de rezultat a fanului și pagina de rezultate pentru tour manager (§16) | P0 |
| TMM-14 | Fișierele randate fără metadate | P0 |
| TMM-15 | Reels pe refrene | P1 |
| TMM-16 | Caruselul | P1 |
| TMM-17 | Stabilizare și LUT | P1 |
| TMM-18 | Încadrare 9:16 după fețe | P1 |
| TMM-19 | Photo dump pe beat | P1 |
| TMM-20 | Sunet de fan din două clipuri, cu crossfade | P1 |
| TMM-21 | Notificare pe email | P1 |
| TMM-22 | Clip personal doar din poze, când fanul nu are clipuri plasate | P1 |
| TMM-23 | Varianta lungă a teaserului (până la 30 s, vârfuri din mai multe piese, pe coloana sonoră) | P1 |
| TMM-24 | Parallax 2.5D, speed ramp, subtitrări cu versurile, clip personal din mai multe piese, regenerare cu indicație de stil | P2 |

## 15. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/fan/{fan_token}/finish` | fanul | pornește `montage_fan` (202, `{job_id}`) |
| GET | `/api/fan/{fan_token}` | fanul | include clipul personal și posterul, cu URL-uri presemnate ([01](01-roluri-si-acces.md)) |
| POST | `/api/concerts/{concert_id}/outputs` | tour manager | `{kinds: ["aftermovie","teaser","reel","carousel"], target_concert_id?}` → `montage_tour` |
| GET | `/api/concerts/{concert_id}/renders` | tour manager, artist; label doar aprobate | rezultatele, cu status |
| POST | `/api/renders/{render_id}/approve` | după [01 §6](01-roluri-si-acces.md) | aprobă |
| POST | `/api/renders/{render_id}/reject` | după [01 §6](01-roluri-si-acces.md) | `{comment}` |
| POST | `/api/renders/{render_id}/regenerate` | tour manager | EDL și randare noi |
| GET | `/api/renders/{render_id}/download` | fanul, pentru rezultatele lui; tour managerul, artistul și label-ul, pentru rezultatele aprobate | URL presemnat |
| GET | `/api/edl/{edl_id}` | tour manager | EDL-ul, pentru depanare |

## 16. Interfață

**Rezultatul fanului:** player (pornește fără sunet, cu buton de sunet), posterul, „Descarcă clipul”, „Descarcă posterul”, „Trimite” (meniul de partajare al telefonului), o frază despre cum a fost făcut („din momentele tale, plus unghiuri de la alți fani de la concert”), „Fă-l din nou” după încărcări noi, „Șterge materialele mele”.

**Rezultatele concertului** (tour manager; artistul vede cardurile și aprobă dacă turneul o cere):

- panoul de generare: ce rezultate, concertul promovat de teaser (completat automat), butonul „Generează”, progresul;
- câte un card pe rezultat: previzualizare, status, „Aprobă” / „Respinge”, „Regenerează”, „Descarcă” (doar după aprobare);
- detaliile EDL-ului pentru depanare: lista shot-urilor cu previzualizări și marcajul variantei pe reguli.

## 17. Criterii de acceptare

- [ ] Pentru persona „ana” din datele de test: clip personal de 30–60 s, 1080×1920, cu cel puțin 60% din durată din materialele ei; fiecare tăietură pe un downbeat (±1 cadru); overlay și card final vizibile; posterul generat.
- [ ] Sincronizarea imagine–sunet în clipul personal: la 3 momente marcate (lovituri de tobă, aplauze), decalajul e de cel mult 2 cadre (verificare manuală).
- [ ] De la „Gata” până la clipul gata: cel mult 5 minute pe laptopul de demo, pentru 3 clipuri de cel mult 60 s.
- [ ] Materialele personei `fara-promo` nu apar în niciun EDL `tour` și nici în clipul personal al altui fan, dar apar în clipul ei personal.
- [ ] Materialele ascunse nu apar în niciun EDL.
- [ ] Un răspuns invalid de la LLM (forțat într-un test) duce la o reîncercare, apoi la varianta pe reguli; randarea se termină cu `fallback_used = true`.
- [ ] Aftermovie: 150–210 s, 1920×1080, coloana sonoră = `tours.aftermovie_song_id`, cel puțin min(8, participanți disponibili) participanți distincți; `status = 'draft'`; descărcarea înainte de aprobare primește 403.
- [ ] Teaser (varianta implicită): 15 s, momentul serii din cel puțin 2 unghiuri, cardul final cu orașul și data concertului promovat din tabelul `concerts`.
- [ ] Fișierele randate nu au metadate de dată sau locație (verificat cu `ffprobe`).
- [ ] Reels (P1): cel mult 6, fiecare pe un refren, 15–30 s.

## 18. Cazuri limită

- **Fanul are doar poze:** clip personal din poze, cu Ken Burns, pe refrenul piesei de titlu (P1); până atunci, doar posterul și mesajul „Încarcă și un clip cu sunet ca să primești clipul personal”.
- **Niciun clip al fanului nu a fost recunoscut:** mesaj cu motivul ([10 §11](10-tour-memory-ingest.md)) și sugestia de a încărca un clip cu sunetul concertului.
- **Un singur unghi pe un slot:** se folosește acel unghi; regizorul vede mai puțini candidați.
- **Fanul are mai puțin de 30 s utilizabile, iar alții nu au acoperit momentul:** clip mai scurt, de minimum 15 s.
- **Piesa coloanei sonore nu are analiză:** beat-uri din librosa.
- **Ultimul concert al turneului:** cardul final al teaserului devine „Mulțumim, {oraș}!”.
- **Randarea eșuează:** o reîncercare, apoi `status = 'failed'` cu motivul vizibil tour managerului.

## 19. Ce nu intră

Generare video peste materialele fanilor (niciodată), postare automată pe rețele sociale, gestiunea licențelor muzicale, streaming live.

## 20. Riscuri

| Risc | Răspuns |
|---|---|
| Remotion randează greu pe laptop | concurență redusă; previzualizare la 720p; aftermovie-ul pentru demo pre-generat |
| LLM-ul e lent sau indisponibil | varianta pe reguli e mereu disponibilă; în modul demo, EDL-urile scenariului sunt salvate |
| Decupajul 9:16 taie subiectul | încadrarea după fețe (P1); verificare vizuală pe datele de test |
| Piesa de studio nu se potrivește cu interpretarea live | pragul de 0,8 din §9 trece automat pe sunetul de fan |

## 21. Întrebări deschise

1. Coloana sonoră a aftermovie-ului la demo e o piesă reală a concertului live, cu drepturi clarificate, pentru că piesele lui Artist X sunt fictive și nu au audio ([02 §5.1](02-date-comune.md)). Rămâne de ales care dintre piesele filmate.
2. Durata implicită a clipului personal: 45 s?
3. Varianta lungă a teaserului merge pe coloana sonoră (propunerea actuală, pentru că momentele vin din piese diferite) sau pe sunetul live al fiecărui moment, cu tranziții?
