# TourMind · Teste · T10 · Tour Memory · ingest

| | |
|---|---|
| **PRD** | [10 · Tour Memory · ingest](../prd/10-tour-memory-ingest.md) |
| **Responsabil** | T1 |
| **Date** | footage-ul și fișierele speciale ([D05 §3](../date-de-test/D05-concert-live-si-asseturi.md)), ofseturile reale ([D05 §4](../date-de-test/D05-concert-live-si-asseturi.md)), piesele de referință ([D05 §2](../date-de-test/D05-concert-live-si-asseturi.md)), curba de la Cluj ([D04](../date-de-test/D04-reactii-cluj.md)) |

## 1. Piesele de referință

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-01 | TMI-01 | I | P0 | `POST /api/songs/{live-1}/reference` cu `live-1.wav`; există `live-1.sections.json` | `analysis.json` în MinIO cu `bpm`, `beats[]`, `downbeats[]`, `sections[]`; secțiunile sunt cele manuale (`sections_source = 'manual'`); `songs.bpm` și `songs.analysis_key` completate |
| TC-TMI-02 | TMI-01 | I | P0 | Același job cu allin1 dezactivat (simulat) și fără fișier de secțiuni pentru `live-2` | beat-urile vin din librosa; jobul se termină `done`, fără secțiuni, cu motivul notat |

## 2. Încărcarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-03 | TMI-02 | E | P0 | Pe `/c/ecou-demo`, viewport iPhone (WebKit și Chromium): consimțământ, „Alege clipuri și poze”, 4 fișiere ale Anei deodată | fiecare fișier are bară de progres și status propriu, până la „Am găsit momentul: «{piesa}», refrenul ✓” sau mesajul de eroare |
| TC-TMI-04 | TMI-03 | A | P0 | `POST /api/uploads/presign` pentru: al 11-lea fișier al unui fan; un fișier de 600 MB; un total de peste 2 GB; un concert cu `uploads_open = false` | 4xx la toate, cu motivul; în rest, `{media_id, put_url, expires_at}` cu `expires_at` la 15 minute |
| TC-TMI-05 | TMI-03 | I | P0 | Upload prin `put_url`, apoi `POST /api/media/{id}/complete` | fișierul ajunge în `raw/concerts/{concert_id}/media/{media_id}.{ext}` fără să treacă prin API (corpul nu apare în log-urile API); se creează jobul `ingest_media` |
| TC-TMI-06 | TMI-03 | I | P0 | Clipul lui Radu de peste 5 minute | `status = 'failed'`, `error = 'too_long'`, fără reîncercare; fanul vede „Clipul are peste 5 minute. Încarcă doar bucata care te interesează.” |
| TC-TMI-07 | TMI-04 | A | P0 | `foto@` încarcă materialele din `_pro`, inclusiv clipul de 6 minute | `source = 'pro'`; limitele sunt 200 de fișiere și 4 GB pe fișier; clipul de 6 minute nu primește `too_long` |
| TC-TMI-08 | TMI-05 | I | P0 | Se procesează clipurile `.mov` HEVC și poza HEIC ale Anei | proxy H.264 redabil în Chrome; copie JPEG a pozei; originalele rămân neatinse în `raw` (același `sha256`) |
| TC-TMI-09 | TMI-05 | M | P0 | De pe un iPhone real, în Safari: se încarcă un clip HEVC și o poză HEIC filmate pe loc | ambele ajung `placed` sau cu un status clar, fără erori de format |

## 3. Pre-procesarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-10 | TMI-06 | I | P0 | Poza Anei cu locația GPS activată | `media.meta` nu conține niciun câmp GPS; `captured_at` vine din `DateTimeOriginal` + `OffsetTimeOriginal`; `device_model` completat |
| TC-TMI-11 | TMI-06 | I | P0 | Un clip al Anei, după pre-procesare | proxy cu latura lungă ≤ 1920 px, 30 fps constant, rotația aplicată; audio WAV mono 22,05 kHz; câte o imagine de previzualizare pentru fiecare fereastră de 2 s |
| TC-TMI-12 | TMI-06 | U | P0 | Un PDF redenumit `clip.mp4` și un fișier `.mov` trunchiat | `unsupported_format`, respectiv `corrupt_file`, ambele cu `status = 'failed'` |

## 4. Plasarea în timp

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-13 | TMI-07 | I | P0 | Toate clipurile cu muzică audibilă din footage, comparate cu `expected/offsets.json` | cel puțin 90% sunt plasate pe piesa corectă, cu eroarea ≤ 0,25 s |
| TC-TMI-14 | TMI-07 | I | P0 | Clipul lui Radu cu alt sunet | `sync_confidence < 0,3`, `status = 'unplaced'`, `error = 'sync_low_confidence'`; nu apare în niciun EDL |
| TC-TMI-15 | TMI-07 | U | P0 | Curbe de corelație sintetice cu `z` cunoscut (4, 8, 12, 16) | `sync_confidence` = 0; 0,5; 1; 1 (`clamp((z − 4) / 8, 0, 1)`) |
| TC-TMI-16 | TMI-07, TMI-11 | I | P0 | Clipul Ioanei filmat fără sunet | `status = 'placed'`, `sync_method = 'exif'`, `sync_confidence = 0,4`; nu intră în `n_sources` și nici în EDL-uri; fanul vede mesajul pentru clipurile fără sunet |
| TC-TMI-17 | TMI-08 | A | P0 | `PUT /api/concerts/{ecou-demo}/performed` cu `start_t` noi pentru `live-1` | `setlist_performed.source = 'manual'`; `concert_offset_s` al clipurilor plasate se recalculează = `start_t + offset_in_song_s` |
| TC-TMI-18 | TMI-09 | I | P0 | Toate pozele cu oră de captură | fiecare e `placed` pe piesa din `expected/offsets.json`, cu `sync_confidence = 0,7` și `offset_in_song_s` din `setlist_performed` |

## 5. Analiza și reacția

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-19 | TMI-10 | I | P0 | Analiza pe ferestre de 2 s pentru clipurile plasate | `blur`, `shake`, `exposure`, `quality`, `crowd_volume` în [0, 1] la toate ferestrele; `quality = 0,5·(1 − blur) + 0,3·(1 − shake) + 0,2·exposure` (± 0,001) |
| TC-TMI-20 | TMI-10 | U | P0 | Un cadru clar și aceeași imagine blurată artificial; un clip stabil și același clip cu tremur adăugat | `blur` și `shake` sunt mai mari pe variantele stricate |
| TC-TMI-21 | TMI-11 | U | P0 | `media_windows` sintetice: o componentă lipsă (`singing`), valori la percentilele 5 și 95, o fereastră fără clipuri | normalizarea `(x − p5) / (p95 − p5)` limitată la [0, 1]; ponderile se renormalizează fără `singing`; netezire pe 3 ferestre; fără întindere min–max (maximul poate fi sub 1); fereastra goală are `reaction = null` și `confidence = 'none'` |
| TC-TMI-22 | TMI-11 | I | P0 | Recalcularea pentru `ecou-demo` după procesarea footage-ului | `reaction_timeline` la fiecare 10 s pe tot concertul; `live-1` are încredere `high` în refren; `live-2` are `n_users = 2` și `insufficient = true` |
| TC-TMI-23 | TMI-11 | A | P0 | `POST /api/concerts/{ecou-cluj}/recompute-reactions` | 409; curba de la Cluj rămâne identică (aceeași sumă de control) |
| TC-TMI-24 | TMI-12 | E | P0 | Se schimbă statusul unui fișier din job, cu pagina fanului deschisă | schimbarea apare în pagină în cel mult 2 s (SSE sau polling) |
| TC-TMI-25 | TMI-13 | E | P0 | Panoul de procesare pentru `ecou-demo`, ca tour manager | cifrele (fani, fișiere, procent sincronizat, poze plasate, erori) coincid cu baza; acoperirea pe piese e corectă; „Ascunde” pune `media.hidden = true` |
| TC-TMI-26 | TMI-13 | A | P0 | `PATCH /api/concerts/{ecou-demo}` cu `uploads_open = false`, apoi cu `status = 'done'` | presign dă 403 după închidere; concertul devine `done` (Show Report se poate genera) |
| TC-TMI-27 | TMI-10, TMI-11 | P | P0 | Un clip de 30 s, pe laptopul de demo: pre-procesare, sincronizare și semnalele P0 | cel mult 60 s; timpul se notează în `README` |

## 6. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMI-28 | TMI-14 | I | P1 | Același clip al Anei încărcat de două ori | al doilea are `status = 'duplicate'` și `duplicate_of`; nu se face o a doua analiză (jobul se termină fără pașii grei) |
| TC-TMI-29 | TMI-15 | I | P1 | Un clip pe care sincronizarea cu piesa de studio îl dă sub 0,3, dar care se suprapune cu clipul-ancoră al lui Mihai | `sync_method = 'audio_anchor'`, eroare ≤ 0,25 s față de `expected/offsets.json` |
| TC-TMI-30 | TMI-16 | I | P1 | Se șterg `start_t` pentru `ecou-demo` și se recalculează din clipuri | `source = 'estimated'`; diferența față de valoarea notată manual e de cel mult 3 s |
| TC-TMI-31 | TMI-17 | I | P1 | Poza lui Mihai primită prin WhatsApp | dacă similaritatea cu un cadru plasat e ≥ 0,88 și cu cel puțin 0,03 peste a doua, poza e `placed` cu `sync_method = 'visual'` și încrederea între 0,3 și 0,7; altfel rămâne `unplaced` |
| TC-TMI-32 | TMI-18 | I | P1 | Semnalele P1 pe footage | `singing`, `shot_type` (cu `shot_conf`), `faces`, `motion` și embedding-ul există; un cadru cu publicul primește `crowd` sau `crowd_singing` |
| TC-TMI-33 | TMI-19 | I | P1 | 5 plasări în 10 s pe același concert | un singur job `recompute_reactions`, pornit la 30 s după ultima plasare |

<!-- acoperire -->
## 7. Acoperire

Cerințe P0 și P1: 19, toate acoperite de cel puțin un test. Cerințe P2: 3, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| TMI-01 | P0 | TC-TMI-01, TC-TMI-02 |
| TMI-02 | P0 | TC-TMI-03 |
| TMI-03 | P0 | TC-TMI-04, TC-TMI-05, TC-TMI-06 |
| TMI-04 | P0 | TC-TMI-07 |
| TMI-05 | P0 | TC-TMI-08, TC-TMI-09 |
| TMI-06 | P0 | TC-TMI-10, TC-TMI-11, TC-TMI-12 |
| TMI-07 | P0 | TC-TMI-13, TC-TMI-14, TC-TMI-15, TC-TMI-16 |
| TMI-08 | P0 | TC-TMI-17 |
| TMI-09 | P0 | TC-TMI-18 |
| TMI-10 | P0 | TC-TMI-19, TC-TMI-20, TC-TMI-27 |
| TMI-11 | P0 | TC-TMI-16, TC-TMI-21, TC-TMI-22, TC-TMI-23, TC-TMI-27 |
| TMI-12 | P0 | TC-TMI-24 |
| TMI-13 | P0 | TC-TMI-25, TC-TMI-26 |
| TMI-14 | P1 | TC-TMI-28 |
| TMI-15 | P1 | TC-TMI-29 |
| TMI-16 | P1 | TC-TMI-30 |
| TMI-17 | P1 | TC-TMI-31 |
| TMI-18 | P1 | TC-TMI-32 |
| TMI-19 | P1 | TC-TMI-33 |
| TMI-20 | P2 | fără test la hackathon |
| TMI-21 | P2 | fără test la hackathon |
| TMI-22 | P2 | fără test la hackathon |
