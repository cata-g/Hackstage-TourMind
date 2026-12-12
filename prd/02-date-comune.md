# TourMind · PRD 02 · Date comune

| | |
|---|---|
| **Responsabil** | T1 (schemă, migrații, seed) · T2 (review) · N1, N2 (date de test) |
| **Prioritate** | must have, gata în primele 2 ore |
| **Folosit de** | toate PRD-urile |
| **Teste** | [T02](../teste/T02-date-comune.md) · conținutul datelor: [D00](../date-de-test/D00-index.md) |

## 1. Scop

Toate funcțiile citesc și scriu în aceeași bază de date. Acest document definește **schema inițială**, organizarea fișierelor în MinIO, formatele fișierelor de intrare și datele de test. Primul issue al fiecăruia (ora 0–2) transformă documentul în `contracts/`. Din acel moment, `contracts/` e sursa de adevăr: orice schimbare de schemă se face întâi acolo.

## 2. Convenții

- Chei primare `uuid` (`gen_random_uuid()`); fiecare tabel are `created_at timestamptz default now()`.
- Momentele absolute în UTC (`timestamptz`). Poziția în concert în `concert_t`: secunde (`numeric(9,3)`) de la urcarea pe scenă.
- Bani în RON, `numeric(12,2)`.
- Numele de tabele și coloane în engleză, `snake_case`. Valorile enumerate sunt `text` cu `CHECK` (mai ușor de schimbat la hackathon decât tipurile `enum`).
- Ștergerea fanilor e reală (`ON DELETE CASCADE` pe tot ce ține de fan), nu logică.
- Coloana `data_label` (`'real'` / `'demonstrativ'`) apare acolo unde interfața trebuie să afișeze eticheta de date demonstrative.

## 3. Schema de referință

Coloanele marcate cu * sunt obligatorii (`NOT NULL`). PRD-ul care deține fiecare tabel apare în paranteză.

### 3.1 Organizare (01, 02)

**`users`** · id*, email* (unic), name*, password_hash*

**`tours`** · id*, name*, artist_name*, artist_tone (tonul textelor scrise de agenți, de exemplu „cald, direct, fără emoji-uri multe”), aftermovie_song_id → songs, artist_approval_required* (bool, implicit `false`), overlay_key, lut_key, intro_key, outro_key, poster_template_key (chei MinIO pentru asset-urile turneului)

**`tour_members`** · tour_id* → tours, user_id* → users, role* ∈ {`tour_manager`, `artist`, `crew`, `label`, `photographer`}; cheie primară (tour_id, user_id)

**`venues`** · id*, name*, city*, address, lat, lon, capacity_total*, stage_width_m, stage_depth_m, power_32a_circuits (int), rent_price_ron, prep_hours, rules_text, layout_svg_key, production_contact_name, production_contact_email, production_contact_phone, language* (implicit `'ro'`), data_label*

**`venue_equipment`** · id*, venue_id* → venues, category* (vezi 21 §4), item*, item_normalized*, qty* (int), spec (jsonb: dimensiuni, de exemplu `{"w_m":2,"d_m":2}` pentru `riser`), notes

**`venue_zones`** · id*, venue_id* → venues, code*, name*, type* ∈ {`seated`, `standing`}, capacity* (int), geometry* (jsonb: `{"kind":"rect","x":…,"y":…,"w":…,"h":…}` în coordonatele planului sălii)

**`concerts`** · id*, tour_id* → tours, venue_id* → venues, code* (unic, apare în QR, de exemplu `ecou-cluj`), date*, stage_time_local* (ora urcării pe scenă), timezone* (implicit `'Europe/Bucharest'`), stage_start_utc (calculat din cele două), status* ∈ {`planned`, `today`, `done`}, uploads_open* (bool), ticket_price_ron, fees_pct (implicit 0,10: comisioane și taxe pe bilet, configurabil), cost_total_ron, cost_source ∈ {`manual`, `tour_planner`}, demo_stats (jsonb, doar pentru concertele demonstrative fără materiale: `{"participants","clips","photos","clips_placed"}`), data_label*

**`songs`** · id*, tour_id* → tours, ref* (identificator scurt, unic pe turneu, de exemplu `ecou`; folosit în fișierele de test și în JSON-ul schimbat cu LLM-ul), title*, duration_s*, tempo* ∈ {`slow`, `up`}, is_title_track* (bool), bpm, reference_audio_key (pista de referință în MinIO), analysis_key (beat-uri și secțiuni, JSON în MinIO), sections_source ∈ {`allin1`, `manual`}

**`setlist`** (planificat) · concert_id* → concerts, position*, song_id* → songs, is_encore* (bool); cheie primară (concert_id, position)

**`setlist_performed`** (cântat) · concert_id*, position*, song_id*, start_t (`concert_t` la începutul piesei), end_t, source* ∈ {`manual`, `seed`, `estimated`, `order`}; cheie primară (concert_id, position). `order` = estimare grosieră din ordinea setlistului ([10 §8.4](10-tour-memory-ingest.md))

### 3.2 Fani și materiale (10, 11)

**`fans`** · id*, concert_id* → concerts, token_hash* (unic), email, consent_processing_at*, consent_promo* (bool), consent_promo_at, consent_version*

**`media`** · id*, concert_id* → concerts, fan_id → fans (`ON DELETE CASCADE`), user_id → users, source* ∈ {`fan`, `pro`, `team`}, type* ∈ {`video`, `photo`}, storage_key*, proxy_key, audio_key, thumbs_prefix, embeddings_key, sha256*, duplicate_of → media, mime*, size_bytes*, original_filename, captured_at, captured_at_source ∈ {`exif`, `quicktime`, `upload`}, device_model, duration_s, width, height, fps, rotation, status* ∈ {`uploaded`, `processing`, `placed`, `unplaced`, `failed`, `duplicate`}, error, song_id → songs, offset_in_song_s, concert_offset_s, sync_method ∈ {`audio_song`, `audio_anchor`, `exif`, `visual`, `manual`}, sync_confidence (0–1), consent_promo* (copiat de la fan la încărcare; `true` pentru `pro` și `team`), hidden* (implicit `false`), analyzed_at, meta (jsonb: metadate tehnice, **fără GPS**)

**`media_windows`** · id*, media_id* → media (`ON DELETE CASCADE`), concert_id*, t0*, t1* (secunde în clip), concert_t0, song_id, section, crowd_volume, singing, motion, blur, shake, exposure, quality, shot_type, shot_conf, faces (int). Toate scorurile sunt `real` între 0 și 1. Index pe (concert_id, concert_t0)

**`reaction_timeline`** · concert_id*, t* (`concert_t` la începutul ferestrei de 10 s), song_id, reaction, volume, singing, density, motion, n_sources* (int), confidence* ∈ {`high`, `medium`, `low`, `none`}; cheie primară (concert_id, t)

**`reactions`** · concert_id*, song_id*, mean, peak, t_peak, n_clips*, n_users*, insufficient* (bool); cheie primară (concert_id, song_id)

**`edl`** · id*, concert_id*, mode* ∈ {`fan`, `tour`}, kind* (ca `renders.kind`), fan_id → fans (`ON DELETE CASCADE`), target_concert_id → concerts (pentru teaser), json* (schema `contracts/json/edl.schema.json`), model, prompt_version, fallback_used* (bool), validation (jsonb)

**`renders`** · id*, concert_id*, edl_id → edl, fan_id → fans (`ON DELETE CASCADE`), kind* ∈ {`personal_clip`, `poster`, `aftermovie`, `reel`, `teaser`, `carousel_image`}, target_concert_id → concerts, storage_key, thumbnail_key, width, height, duration_s, status* ∈ {`queued`, `rendering`, `ready`, `draft`, `approved`, `rejected`, `failed`, `needs_rerender`}, approved_by → users, approved_at, error

**`jobs`** · id*, kind* ∈ {`analyze_song`, `ingest_media`, `recompute_reactions`, `montage_fan`, `montage_tour`, `report_generate`, `rider_extract`, `rider_audit`, `index_document`, `radar_recompute`, `radar_proposals`}, concert_id, payload* (jsonb), status* ∈ {`queued`, `running`, `done`, `failed`}, attempts* (int), error, started_at, finished_at

### 3.3 Bilete (23, 24)

**`ticket_sales`** · id*, concert_id* → concerts, date*, zone_id → venue_zones, sold* (int, **bilete vândute în ziua respectivă**, nu cumulat), source* ∈ {`csv`, `seed`}; unic pe (concert_id, date, zone_id)

**`sales_curve`** · days_before* (int, cheie primară), expected_share* (0–1, procentul cumulat așteptat la acel număr de zile înainte de concert). Între puncte se interpolează liniar

Gradul de ocupare se calculează prin join (`ticket_sales` + `concerts`/`venues`/`venue_zones`), nu se salvează separat.

### 3.4 Rider (21)

**`riders`** · id*, tour_id*, document_id* → documents, version*, status* ∈ {`pending`, `done`, `failed`}, extraction (jsonb: rezultatul verificării extragerii, cu mesajul și canalele, [21 §5.1](21-rider-auditor.md)), error (de exemplu `scanned_pdf`)

**`rider_items`** · id*, rider_id* → riders, category*, item*, item_normalized*, qty*, channel (text, de exemplu `"12"` sau `"8-10, 15-16"`), spec (jsonb: dimensiuni minime pentru `stage` și `riser`, de exemplu `{"min_w_m":10,"min_d_m":6}`), brought_by_band* (bool), notes, source_page, raw_text

**`rider_audits`** · id*, rider_id*, concert_id*, venue_id*, status* ∈ {`done`, `failed`}, counts (jsonb `{"green":…,"yellow":…,"red":…}`), stage_plot (jsonb, schema `contracts/json/stage_plot.schema.json`), error

**`rider_checks`** · id*, audit_id* → rider_audits, rider_item_id → rider_items, requirement_label*, status* ∈ {`green`, `yellow`, `red`}, venue_value, reason*, resolved_at, resolved_note (marcarea ca rezolvată, P1)

**`rider_emails`** · id*, audit_id*, to_email, subject*, body*, status* ∈ {`draft`, `copied`, `opened_mailto`}

### 3.5 Documente, Crew Copilot și rapoarte (20, 22)

**`documents`** · id*, tour_id*, concert_id, venue_id, kind* ∈ {`rider`, `venue_sheet`, `venue_rules`, `day_sheet`, `contract`, `other`}, title*, storage_key, mime, visibility* ∈ {`team`, `managers`}, version* (int), superseded_by → documents, indexed_at

**`doc_chunks`** · id*, document_id* → documents (`ON DELETE CASCADE`), page, section, text*, embedding* (`vector(D)`, D după modelul ales la ora 0)

**`day_sheets`** · concert_id* (cheie primară), items* (jsonb `[{"time":"14:00","label":"Încărcarea echipamentului","note":"intrarea din spate"}]`, `note` opțional), hotel (jsonb), contacts (jsonb `[{"name","role","phone","visibility"}]`), share_token (unic, 32 de octeți aleatori; gol până la prima generare), document_id → documents (versiunea text indexată), updated_at*

Tokenul de partajare se păstrează ca atare, nu ca hash, ca tour managerul să poată copia link-ul din nou: dă acces doar la citirea programului, care e oricum în aceeași bază de date. Regenerarea lui oprește link-ul vechi.

**`copilot_messages`** · id*, concert_id*, user_id*, question*, answer* (jsonb, schema `contracts/json/copilot_answer.schema.json`), latency_ms

**`show_issues`** · id*, concert_id*, reported_by → users, text*, severity* ∈ {`info`, `minor`, `major`}

**`show_reports`** · id*, concert_id*, json* (schema `contracts/json/show_report.schema.json`), summary_text, model, data_label*

### 3.6 Tour Radar și aprobări (01, 23)

**`approvals`** · id*, concert_id* (concertul vizat), kind* ∈ {`render`, `post`, `setlist`}, ref_id (de exemplu `renders.id`), payload* (propunerea), status* ∈ {`proposed`, `approved`, `edited`, `rejected`}, edited_payload, comment (obligatoriu la respingere), proposed_by* ∈ {`agent`, `user`}, decided_by → users, decided_at

`edited` = aprobat cu modificări; versiunea finală e în `edited_payload`.

### 3.7 Tour Planner (24)

**`city_profiles`** · id*, city* (unic), population, population_source, audience_notes, promo_methods (jsonb `[{"method","why","source_url"}]`), neighbors (jsonb `[{"city","km","drive_min"}]`), data_label*

**`budget_lines`** · id*, concert_id*, category* ∈ {`rent`, `crew`, `production`, `transport`, `accommodation`, `marketing`, `other`}, label*, qty*, unit_cost_ron*, amount_ron (calculat: qty × unit_cost_ron), notes

**`team_roster`** · id*, tour_id*, name*, role_label*, phone, email, day_rate_ron, availability_notes, backup_name, visibility* (implicit `managers`)

## 4. Fișierele în MinIO

Cheile conțin doar ID-uri, niciodată nume de oameni. Legătura cu persoana există doar în baza de date.

| Bucket | Cheie | Conținut |
|---|---|---|
| `raw` | `concerts/{concert_id}/media/{media_id}{.ext}` | originalele încărcate |
| `derived` | `concerts/{concert_id}/media/{media_id}/proxy.mp4`, `photo.jpg` (copia JPEG pentru HEIC), `audio.wav`, `thumbs/{n}.jpg`, `embeddings.npz` | derivatele de procesare |
| `reference` | `tours/{tour_id}/songs/{song_id}.wav`, `{song_id}.analysis.json`, `{song_id}.sections.json` (secțiuni manuale, opțional), `{song_id}.sync.npz` (trăsăturile pentru sincronizare) | piesele de referință și analiza lor |
| `documents` | `tours/{tour_id}/docs/{document_id}.{ext}` | ridere, fișe, regulamente, contracte |
| `renders` | `concerts/{concert_id}/renders/{render_id}.{mp4 \| jpg}`, `concerts/{concert_id}/cuts/{edl_id}/{n}.mp4` | rezultatele și bucățile intermediare (șterse după randare) |
| `assets` | `tours/{tour_id}/assets/…`, `venues/{venue_id}/layout.svg` | overlay, LUT, intro, outro, șablon de poster, planul sălii |

Bucket-urile sunt private. Fișierele se servesc prin URL-uri presemnate de scurtă durată, emise de API după verificarea permisiunilor.

## 5. Fișierele de intrare

### 5.1 `testdata/tour.json` · turneul, piesele, concertele

```json
{
  "tour": { "name": "Ecou", "artist_name": "Artist X", "artist_tone": "cald, direct, energic", "aftermovie_song": "live-1" },
  "songs": [
    { "ref": "ecou", "title": "Ecou", "duration_s": 270, "tempo": "up", "is_title_track": true,
      "sections": "reference/ecou.sections.json" },
    { "ref": "live-1", "title": "{prima piesă filmată}", "duration_s": 215, "tempo": "up", "is_title_track": false,
      "reference": "reference/live-1.wav", "sections": "reference/live-1.sections.json" }
  ],
  "concerts": [
    { "code": "ecou-cluj", "venue": "hala-somes", "date": "2027-02-27", "stage_time": "21:00",
      "ticket_price_ron": 120, "fees_pct": 0.10, "cost_total_ron": null, "status": "done", "data_label": "demonstrativ",
      "setlist": ["inceput", "drumul", "neon", "ploaie", "fara-harta", "scrisoare", "liniste", "foc", "ecou", "oras", "valuri", "doi", "ultimul-tren"],
      "encore": ["acasa"] },
    { "code": "ecou-demo", "venue": "sala-live", "date": "{data filmării}", "stage_time": "{ora}", "status": "today",
      "uploads_open": true, "data_label": "real", "setlist": ["live-1", "live-2"], "encore": [],
      "performed": [ { "song": "live-1", "start_t": 0 } ] }
  ]
}
```

Pentru concertele demonstrative, momentele de început ale pieselor vin din fișierul de reacții (§5.6). Pentru concertul live, `performed` e opțional: dacă lipsește, momentele se estimează din clipuri ([10 §8.4](10-tour-memory-ingest.md)).

Cele 4 concerte ale turneului au în seed același setlist standard, cu 14 piese, ca în studiul de caz. Brașovul are `"cost_total_ron": 75000` și `"cost_source": "manual"`, ca Tour Radar să arate alerta de break-even și fără Tour Planner ([23 §6](23-tour-radar.md)); liniile de buget pentru aceeași sumă sunt în `testdata/budget/ecou-brasov.json` ([24 §6](24-tour-planner.md)). Iași are 62.000 RON (fără alertă), iar Timișoara nu are cost, ca să se vadă mesajul „Adaugă costul total”.

Piesele lui Artist X sunt fictive: nu au audio, iar Ecou are doar secțiuni adnotate, pentru „refrenul piesei «Ecou»” din raport. Piesele concertului live (`live-1`, `live-2`) au audio de referință, cu drepturi clarificate; una dintre ele e coloana sonoră a aftermovie-ului. Conținutul complet al fișierelor de test e în [D00](../date-de-test/D00-index.md).

### 5.2 `testdata/venues/{venue_ref}.json` · fișa structurată a sălii

```json
{
  "name": "Hala Someș", "city": "Cluj-Napoca", "lat": 46.77, "lon": 23.59, "capacity_total": 1200,
  "stage": { "width_m": 12, "depth_m": 7 }, "power_32a_circuits": 2, "language": "ro",
  "rent_price_ron": null, "prep_hours": 6,
  "equipment": [ { "category": "monitor", "item": "wedge", "qty": 4 },
                 { "category": "mic", "item": "Shure SM58", "qty": 6 }, { "category": "mic", "item": "Shure SM57", "qty": 6 },
                 { "category": "mic", "item": "Shure Beta 91A", "qty": 1 }, { "category": "mic", "item": "Shure Beta 58A", "qty": 2 },
                 { "category": "di", "item": "DI activ", "qty": 4 },
                 { "category": "monitor", "item": "sidefill", "qty": 2 }, { "category": "monitor", "item": "drum fill", "qty": 1 },
                 { "category": "riser", "item": "praticabil", "qty": 1, "spec": { "w_m": 2, "d_m": 2 } } ],
  "zones": [ { "code": "A", "name": "Standing față", "type": "standing", "capacity": 800,
               "geometry": { "kind": "rect", "x": 0, "y": 0, "w": 600, "h": 300 } },
             { "code": "B", "name": "Tribună", "type": "seated", "capacity": 400,
               "geometry": { "kind": "rect", "x": 0, "y": 320, "w": 600, "h": 150 } } ],
  "rules_text": "Standurile de merch doar în foaier. Nu se lipesc afișe pe fațadă fără acord.",
  "contact": { "name": "Mihai P.", "email": "productie@exemplu.ro", "phone": "+40 7xx xxx xxx" },
  "data_label": "demonstrativ"
}
```

Aceeași sală are și o versiune PDF în `testdata/docs/` (pentru RAG), cu aceleași valori.

### 5.3 `testdata/tickets/ticket_sales.csv` · vânzări zilnice

```csv
concert_code,date,zone_code,sold
ecou-brasov,2027-02-10,A,14
ecou-brasov,2027-02-10,B,3
```

`sold` = biletele vândute **în ziua respectivă**. `zone_code` gol = vânzare fără zonă.

Totalurile cumulate până la 28 februarie 2027 reproduc studiul de caz: Cluj 1.200 din 1.200 (sold out, concert jucat), Iași 702 din 900, Brașov 400 din 1.000, Timișoara 392 din 800.

### 5.4 `testdata/tickets/sales_curve.json` · curba așteptată

```json
[ {"days_before": 60, "expected_share": 0.15}, {"days_before": 45, "expected_share": 0.30},
  {"days_before": 27, "expected_share": 0.45}, {"days_before": 20, "expected_share": 0.62},
  {"days_before": 14, "expected_share": 0.70}, {"days_before": 6, "expected_share": 0.82},
  {"days_before": 0, "expected_share": 1.00} ]
```

Curba e o ipoteză de lucru, etichetată ca atare în interfață. Valorile la 27, 20 și 6 zile reproduc exemplele din studiul de caz.

### 5.5 `testdata/reference/{song_ref}.sections.json` · secțiuni adnotate manual (rezervă pentru allin1)

```json
{ "bpm": 124, "sections": [ {"start": 0.0, "end": 12.4, "label": "intro"}, {"start": 12.4, "end": 41.2, "label": "verse"},
                            {"start": 41.2, "end": 70.1, "label": "chorus"} ] }
```

### 5.6 Alte fișiere

| Fișier | Format | Folosit de |
|---|---|---|
| `testdata/daysheets/{concert_code}.json` | ca `day_sheets.items`, `hotel`, `contacts` | 22 |
| `testdata/docs/*.pdf`, `*.md` | rider-ul, fișele sălilor (fără reguli: regulile vin din `rules_text`), răspunsul sălii Hala Someș la emailul din Rider Auditor, un contract demonstrativ (`visibility: managers`) | 21, 22 |
| `testdata/seed/reactions_{concert_code}.json` | reacția pe piese (`mean`, `peak`, `t_peak`, `n_users`, `n_clips`), `start_t` al pieselor și cifrele concertului (`kpis`: participanți, clipuri, poze, clipuri plasate) | 20, 23 |
| `testdata/seed/issues_{concert_code}.json` | problemele echipei: `[{"time":"15:40","severity":"major","text":"…"}]` | 20 |
| `testdata/budget/{concert_code}.json` | liniile de buget, ca `budget_lines` | 24 |
| `testdata/copilot_eval.json` | 10–15 întrebări cu sursa așteptată, dintre care 3 fără răspuns în documente | 22 |
| `testdata/expected/offsets.json` | ofsetul real al clipurilor de test, notat manual de N1 | 10 |
| `testdata/expected/rider_items.json` | toate cerințele rider-ului de test, scrise manual (verificarea extragerii) | 21 |
| `testdata/expected/rider_{venue_ref}.json` | nepotrivirile introduse intenționat în fiecare fișă (§6.4) | 21 |
| `testdata/cities/{city}.md` | cardurile de oraș cercetate de N1, cu surse | 24 |
| `testdata/assets/` | overlay 9:16 și 16:9, LUT `.cube`, intro, outro, șablon de poster (de la N2) | 11 |

Din fișierul de reacții demonstrative, scriptul de seed generează, determinist:

- `reactions`, ca în fișier;
- `reaction_timeline`: o curbă netedă pe fiecare piesă, cu media piesei și vârful la `t_peak`, cu valoarea `peak`; `n_sources` pe fereastră vine din `n_users` al piesei (mai mare în refrene), iar între piese e 0–1;
- `concerts.demo_stats`, din `kpis`;
- `data_label = 'demonstrativ'` pe concertele și sălile turneului demonstrativ (tabelele de reacții nu au coloana; eticheta vine de la concert).

Concertele demonstrative nu au clipuri sau poze reale. Reacțiile lor nu se recalculează ([10 §10](10-tour-memory-ingest.md)), iar funcțiile care arată clipuri (momentele din Show Report, teaserul) folosesc concertul live.

## 6. Date de test

### 6.1 Structura

```
testdata/
├── tour.json
├── venues/            ← o fișă JSON pe sală (+ PDF în docs/)
├── docs/              ← rider PDF, fișe PDF, răspunsul sălii, contract demonstrativ
├── tickets/           ← ticket_sales.csv, sales_curve.json
├── reference/         ← piesele concertului live (.wav + .sections.json), secțiunile piesei Ecou
├── footage/
│   ├── ana/           ← clipuri + poze, persona.json
│   ├── mihai/
│   ├── ioana/
│   ├── radu/
│   ├── fara-promo/    ← persona cu consent_promo = false (test de filtrare)
│   └── _pro/          ← materialele fotografului
├── daysheets/
├── seed/              ← reacții, cifre și probleme demonstrative pentru Cluj
├── budget/            ← liniile de buget pentru Brașov
├── cities/            ← carduri de oraș (Tour Planner)
├── assets/            ← de la N2
├── expected/          ← rezultatele așteptate
└── copilot_eval.json
```

`footage/{persona}/persona.json`: `{"name": "Ana", "consent_promo": true, "email": null}`.

### 6.2 Ce trebuie să conțină footage-ul

- **Aceeași interpretare din 4–6 unghiuri**, filmată simultan. Sincronizarea are nevoie de mai multe clipuri din același moment; clipuri de la concerte diferite nu funcționează.
- Clipuri de 10–60 s, unele începute în mijlocul piesei; cel puțin un clip mai lung (≥ 90 s), folosit ca ancoră.
- Poze în timpul piesei, cu data și ora păstrate. Fișierele se transferă ca originale (cablu, AirDrop, drive), **nu prin WhatsApp**, care șterge metadatele.
- Momente cu publicul care cântă și aplaudă, ca semnalele de reacție să aibă ce măsura.
- Cel puțin un clip fără legătură cu concertul (alt sunet), pentru testul de respingere.
- **Doar materiale folosite legal:** footage oferit de organizatori sau de un artist partener, cu acord scris, ori filmat de noi, cu acordul trupei și al celor filmați. Piesa de referință are drepturile clarificate.

### 6.3 Conturile de demo

Seed-ul creează câte un cont pe rol (`tm@`, `artist@`, `crew@`, `label@`, `foto@` pe domeniul `tourmind.demo`), cu parola din `.env`. Concertele au codurile `ecou-cluj`, `ecou-iasi`, `ecou-brasov`, `ecou-timisoara` și `ecou-demo` (concertul live).

### 6.4 Rider-ul și sălile de test

- **Rider-ul** (`rider_artistx_2027.pdf`, generat din calculator): input list cu 16 canale și restul cerințelor din studiul de caz, 24 de cerințe în total, toate trecute în `expected/rider_items.json`.
- **Hala Someș (Cluj):** exact rezultatul din studiul de caz: 20 verzi, 2 roșii (3 circuite de 32 A cerute față de 2; 5 monitoare față de 4), 2 galbene (KSM9 față de Beta 58A; 6 DI-uri față de 4).
- **Arena Tâmpa (Brașov), sala din demo:** cel puțin un roșu și un galben, vizibile pe planul de scenă.
- **Sala Copou și Clubul Bega:** cel puțin o nepotrivire fiecare, plus o categorie pe care fișa nu o menționează (rezultat galben).

## 7. `contracts/`

```
contracts/
├── db/migrations/              ← SQL, în ordine (0001_init.sql …)
├── json/
│   ├── edl.schema.json
│   ├── director_input.schema.json
│   ├── director_output.schema.json
│   ├── remotion_props.schema.json
│   ├── rider_requirements.schema.json
│   ├── stage_plot.schema.json
│   ├── copilot_answer.schema.json
│   ├── show_report.schema.json
│   ├── setlist_proposal.schema.json
│   └── post_proposal.schema.json
├── data/                       ← configurări citite de cod (curba de vânzare e în testdata/tickets/)
│   ├── equipment_aliases.json  ← „SM-58” = „SM58” …
│   └── equipment_equivalents.json
└── api/openapi.yaml            ← generat din FastAPI
```

Modelele Pydantic și tipurile TypeScript se generează din schemele JSON (de exemplu cu `datamodel-code-generator` și `json-schema-to-typescript`), ca backend-ul și frontend-ul să folosească exact aceleași formate.

## 8. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| DAT-01 | Migrațiile din `contracts/db/` creează schema din §3 pe o bază goală | P0 |
| DAT-02 | `make seed` încarcă `testdata/` (turneu, săli, concerte, setlisturi, bilete, curba de vânzare, documente, day sheets, reacții, cifre și probleme demonstrative, bugetul Brașovului, conturi) | P0 |
| DAT-03 | Bucket-urile din §4 se creează automat la pornirea `docker-compose` | P0 |
| DAT-04 | Schemele JSON din §7 există și sunt folosite pentru validare în backend și pentru tipuri în frontend | P0 |
| DAT-05 | `make check-testdata` verifică fișierele: formatele din §5, poze cu dată și oră, footage cu `creation_time`, persona `fara-promo` prezentă, suma capacităților zonelor egală cu `capacity_total` | P1 |
| DAT-06 | `make reset` golește baza și MinIO și reface seed-ul (pentru repetiții) | P1 |

## 9. Criterii de acceptare

- [ ] Pe o mașină curată, `docker-compose up` + migrații + `make seed` rulează fără erori.
- [ ] După seed: 5 concerte; cel puțin 14 piese (cele ale turneului plus, dacă e cazul, cele ale concertului live); setlisturi pentru fiecare concert; 5 săli (cele 4 ale turneului, cu echipamente și zone, plus sala concertului live); vânzările celor 4 concerte ale turneului, cu totalurile din §5.3; cele 5 conturi de demo funcționale.
- [ ] `reaction_timeline` pentru Cluj are puncte la fiecare 10 s pe toată durata concertului, cu vârful 0,96 la `t = 2710`; `reactions` reproduce valorile din studiul de caz (media serii 0,62); concertul are `data_label = 'demonstrativ'`.
- [ ] Brașovul are `cost_total_ron = 75000`, iar liniile din `testdata/budget/ecou-brasov.json` au aceeași sumă.
- [ ] Nicio cheie din MinIO nu conține nume sau email.
- [ ] Un endpoint care primește un JSON invalid față de schema din `contracts/json/` răspunde 422 cu eroarea de validare.

## 10. Întrebări deschise

1. Modelul de embeddings (și deci dimensiunea `D` din `doc_chunks`) se alege la ora 0.
2. Ce piese reale intră în concertul live (`live-1`, `live-2`) și care dintre ele e coloana sonoră a aftermovie-ului se decide după filmare. Decis: concertul `ecou-demo` are setlistul format doar din piesele filmate, separat de piesele fictive ale lui Artist X.
