# TourMind · PRD 10 · Tour Memory · ingest

De la clipul încărcat de fan până la reacția publicului pe fiecare piesă.

| | |
|---|---|
| **Responsabil** | T1 |
| **Prioritate** | must have |
| **Depinde de** | [01](01-roluri-si-acces.md) (consimțământ, roluri) · [02](02-date-comune.md) (`media`, `media_windows`, `reaction_timeline`, `reactions`, `songs`, `setlist_performed`, `jobs`) |
| **Folosit de** | [11](11-tour-memory-montaj.md) (montaj) · [20](20-show-report.md) (raport) · [23](23-tour-radar.md) (setlist, teaser) |
| **Teste** | [T10](../teste/T10-tour-memory-ingest.md) |

## 1. Scop

Fanii și fotografii încarcă clipuri și poze de la concert. Sistemul le pregătește, află exact în ce moment al concertului a fost filmat fiecare clip, analizează calitatea imaginii și reacția publicului, apoi calculează cât de intens a reacționat sala la fiecare piesă. Rezultatul sunt materiale plasate pe axa concertului, gata de montaj, și scorurile de reacție folosite de raport și de recomandări.

## 2. Scenarii

1. **Fanul** scanează QR-ul la concert sau după, își dă acordul, încarcă 1–10 fișiere de pe telefon și vede pentru fiecare dacă a fost recunoscut („Am găsit momentul: «Ecou», refrenul”).
2. **Fotograful** încarcă dintr-odată zeci de fișiere de calitate, care intră cu prioritate în montaj.
3. **Tour managerul** urmărește procesarea: câți fani au participat, ce procent din clipuri s-a sincronizat, ce piese sunt bine acoperite. Ascunde materialele nepotrivite.
4. **Sistemul** recalculează reacția publicului pe măsură ce intră materiale noi.

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| clipuri și poze (fani, fotografi, echipă) | `media` cu poziția pe axa concertului (`concert_offset_s`), piesa, metoda și încrederea sincronizării |
| piesele de referință ale turneului (`.wav`) și, opțional, secțiunile adnotate manual | analiza pieselor: tempo, beat-uri, downbeat-uri, secțiuni |
| setlistul concertului și ora urcării pe scenă | `setlist_performed` cu momentul de început al fiecărei piese |
| | `media_windows`: scoruri de calitate și de reacție la fiecare 2 s din fiecare clip |
| | `reaction_timeline` (la fiecare 10 s) și `reactions` (pe piesă) |

## 4. Fluxul, pe scurt

1. **Pregătirea pieselor**, o singură dată pe piesă (§5).
2. **Încărcarea**: URL presemnat → fișierul merge direct în MinIO → job `ingest_media` (§6).
3. **Pre-procesarea**: metadate, proxy, pistă audio, imagini de previzualizare (§7).
4. **Plasarea în timp**: clipurile prin sunet, pozele prin ora capturii sau prin imagine (§8).
5. **Analiza** pe ferestre de 2 s (§9).
6. **Reacția publicului**, recalculată pentru tot concertul (§10).

Fiecare pas e o funcție idempotentă care primește un `media_id` (sau un `song_id`, un `concert_id`). Rezultatele se scriu în Postgres și MinIO; dacă un pas e rulat din nou pe același fișier (același `sha256`), nu se reface nimic.

## 5. Pregătirea pieselor (job `analyze_song`)

Rulează când tour managerul încarcă piesa de referință (sau la seed).

1. Conversie la WAV mono, 22,05 kHz.
2. **allin1** → tempo, beat-uri, downbeat-uri, secțiuni cu etichete (`intro`, `verse`, `chorus`, `bridge`, `outro` …).
3. Dacă există `testdata/reference/{song}.sections.json` (sau secțiuni introduse manual), secțiunile manuale au prioritate (`sections_source = 'manual'`). Dacă allin1 nu rulează, beat-urile vin din `librosa.beat.beat_track`.
4. Se precalculează și se salvează trăsăturile folosite la sincronizare (chroma, anvelopa de onset) și, dacă Demucs e activ, pista de voce a piesei.
5. Rezultatul: `{song_id}.analysis.json` în MinIO (`bpm`, `beats[]`, `downbeats[]`, `sections[]`), plus `songs.bpm` și `songs.analysis_key`.

## 6. Încărcarea

**Fanul** (`/c/{concert_code}`, după consimțământ, [01 §5](01-roluri-si-acces.md)):

- Alege unul sau mai multe fișiere. Formate acceptate: video `mp4`, `mov` (H.264 sau HEVC); poze `jpg`, `jpeg`, `heic`, `png`. Limite: 10 fișiere, maximum 500 MB pe fișier, 2 GB în total pe fan și 5 minute pe clip (un clip mai lung primește eroarea `too_long`, §11).
- Pentru fiecare fișier: `POST /api/uploads/presign` → upload direct în MinIO cu bară de progres → `POST /api/media/{id}/complete` → job `ingest_media`.
- Încărcarea e posibilă doar cât `concerts.uploads_open = true`.
- Fiecare fișier are un status vizibil, actualizat în cel mult 2 s (SSE sau polling).
- Butonul „Gata, fă-mi clipul” pornește montajul personal ([11](11-tour-memory-montaj.md)).

**Fotograful** (cont cu rol `photographer`, pagina de încărcare a concertului): același flux, `source = 'pro'`, limite mai mari (200 de fișiere, 4 GB pe fișier, fără limită de durată).

**Echipa** (tour manager): poate încărca și ea, cu `source = 'team'`.

**Duplicate:** worker-ul calculează `sha256` după încărcare. Dacă același fișier există deja la concert, primește `status = 'duplicate'` și `duplicate_of`, iar analiza se refolosește. Pentru clipul personal, duplicatul contează ca material al fanului care l-a încărcat.

## 7. Pre-procesarea (prima parte a jobului `ingest_media`)

1. Tipul fișierului se verifică după conținut (`ffprobe` pentru video, `Pillow`/`pillow-heif` pentru poze), nu după extensie.
2. **Metadate.** Video: durată, fps, rezoluție, rotație, codec și momentul capturii (`com.apple.quicktime.creationdate`, care include fusul orar, sau `creation_time`). Poze: `DateTimeOriginal`, `OffsetTimeOriginal`, `SubSecTimeOriginal`, `Make`, `Model`, citite cu o listă explicită de taguri. **Tagurile GPS nu se citesc** și nu ajung în `media.meta`.
3. `captured_at`: din metadate, cu fusul orar din fișier; dacă lipsește fusul, se folosește `concerts.timezone`; dacă lipsește data, rămâne `null`.
4. **Proxy video:** H.264, latura lungă de maximum 1920 px, 30 fps constant, rotația aplicată.
5. **Audio:** WAV mono 22,05 kHz, pentru sincronizare și analiză.
6. **Previzualizări:** câte o imagine la mijlocul fiecărei ferestre de 2 s.
7. Pozele HEIC primesc o copie JPEG pentru procesare; originalul rămâne neatins în `raw`.

## 8. Plasarea în timp

### 8.1 Clipuri: sincronizare cu piesa de referință (`sync_method = 'audio_song'`)

1. **Piesele candidate.** Dacă se știu `captured_at` și ora urcării pe scenă, se estimează momentul filmării în concert și se compară doar cu piesele cântate în intervalul ±5 minute. Altfel, cu toate piesele din setlist.
2. **Comparația.** Pentru fiecare piesă candidată: corelație încrucișată normalizată între trăsăturile clipului și ale piesei: chroma (pondere 0,7) și anvelopa de onset (pondere 0,3), pe pași de 512 eșantioane (~23 ms), cu rafinare sub-pas prin interpolare parabolică. Se acceptă și suprapuneri parțiale la capetele piesei, dacă acoperă cel puțin 70% din clip.
3. **Ofsetul** e decalajul cu corelația maximă: `offset_in_song_s`.
4. **Încrederea:** `z = (max − mediană) / dispersie` pe curba de corelație, apoi `sync_confidence = clamp((z − 4) / 8, 0, 1)`. Pragurile se calibrează pe datele de test (`expected/offsets.json`) la orele 3–6.
5. Se păstrează piesa cu încrederea cea mai mare. Sub 0,3 se încearcă metoda din §8.2; dacă nici ea nu reușește, clipul devine `unplaced`.

### 8.2 Clipuri: sincronizare cu o ancoră (`sync_method = 'audio_anchor'`, P1)

Versiunea live a unei piese poate diferi de cea de studio (tempo, aranjament). Dacă piesa de referință nu se potrivește:

- **Ancora** e un clip deja plasat cu `sync_confidence ≥ 0,6` sau, în lipsa lui, cel mai lung clip al piesei, plasat manual de tour manager.
- Clipul se compară direct cu ancorele (același algoritm, clip cu clip). Ofsetul = ofsetul ancorei + decalajul găsit.
- Se face un singur salt (clip → ancoră), ca erorile să nu se adune.

În viitor, înregistrarea de la mixer a întregului concert va fi referința ideală: un singur fișier, direct pe axa concertului (P2).

### 8.3 Clipuri lungi (P2)

Un clip de peste 90 s cu încredere mică se taie în bucăți de 30 s, sincronizate separat. Dacă bucățile indică aceeași piesă cu ofseturi consecvente, clipul e plasat; dacă indică două piese consecutive, se plasează după prima, iar împărțirea se notează în `media.meta`.

### 8.4 Începutul pieselor și axa concertului

Poziția pe axa concertului: `concert_offset_s = setlist_performed.start_t + offset_in_song_s`.

`start_t` pentru fiecare piesă vine, în ordine:

1. din seed sau introdus manual de tour manager (`source = 'manual'` / `'seed'`) (P0);
2. estimat din clipuri (`source = 'estimated'`, P1): pentru fiecare clip plasat care are `captured_at`, `start_t ≈ (captured_at − stage_start_utc) − offset_in_song_s`. Se ia mediana pe clipurile piesei (minimum 2);
3. din ordinea setlistului: sfârșitul piesei anterioare + 60 s (`source = 'order'`, estimare grosieră).

Ceasurile telefoanelor diferă cu câteva secunde, dar asta afectează doar poziția absolută a piesei. Clipurile aceleiași piese rămân aliniate precis între ele, pentru că sunt sincronizate prin sunet.

### 8.5 Poze

1. **Cu oră de captură** (`sync_method = 'exif'`, P0): `concert_t = captured_at − stage_start_utc`. Dacă momentul cade în timpul concertului, poza e `placed`, cu `sync_confidence = 0,7`, iar piesa și `offset_in_song_s` rezultă din `setlist_performed`.
2. **Corecția ceasului telefonului** (P2): dacă același fan are și clipuri plasate prin sunet, diferența mediană dintre ora telefonului și poziția reală a clipurilor se aplică și pozelor lui (`sync_confidence = 0,8`).
3. **Fără oră de captură** (`sync_method = 'visual'`, P1): embedding-ul CLIP al pozei se compară cu previzualizările clipurilor plasate. Dacă cea mai bună potrivire are similaritate cosinus ≥ 0,88 și e cu cel puțin 0,03 peste a doua (dintr-un alt moment), poza primește momentul acelei previzualizări, cu `sync_confidence = clamp((cos − 0,88) / 0,12, 0,3, 0,7)`. Altfel rămâne `unplaced`.
4. O poză `unplaced` nu apare pe axa concertului și nu intră în montaj.

După fiecare plasare se programează recalcularea reacției pentru concert (cu debounce de 30 s).

## 9. Analiza pe ferestre de 2 s

Se analizează clipurile `placed` și pozele `placed` sau cu `source = 'pro'`. Fiecare fereastră devine un rând în `media_windows`, cu `concert_t0`, piesa și secțiunea. Toate scorurile sunt între 0 și 1.

| Semnal | Cum se calculează | Prioritate |
|---|---|---|
| `blur` | varianța Laplacianului pe 3 cadre, normalizată pe percentilele concertului (0 = clar, 1 = neclar) | P0 |
| `shake` | mediana mișcării globale între cadre (corelație de fază la 5 fps), normalizată (0 = stabil) | P0 |
| `exposure` | luminozitatea medie față de 0,45 și procentul de zone arse sau negre (1 = bine expus) | P0 |
| `quality` | `0,5·(1 − blur) + 0,3·(1 − shake) + 0,2·exposure` | P0 |
| `crowd_volume` | energia sunetului din clip peste energia piesei de referință la același ofset (dB), normalizată **în cadrul clipului** (telefoanele își ajustează automat nivelul), apoi pe percentilele concertului. Între piese, doar energia clipului (aplauze) | P0 |
| `singing` | vocea separată cu Demucs din clip față de vocea piesei de referință la același ofset; pozitiv când publicul cântă, mai ales unde solistul tace | P1 |
| `shot_type` | open_clip zero-shot pe cadrul din mijloc: `stage_wide`, `stage_close`, `crowd`, `crowd_singing`, `other`, cu `shot_conf` | P1 |
| `faces` | numărul de fețe (MediaPipe), fără identificare; folosit doar pentru încadrare | P1 |
| `motion` | fluxul optic (Farnebäck) după scăderea mișcării camerei, doar pe cadrele cu publicul | P1 |
| embedding | vectorul CLIP al cadrului din mijloc, salvat în `embeddings.npz` (pentru poze fără oră și pentru diversitate în montaj) | P1 |

Pozele primesc un singur rând (`t0 = t1 = 0`), cu `blur`, `exposure`, `quality`, `shot_type`, `faces` și embedding.

`media.analyzed_at` se completează la final.

## 10. Reacția publicului (job `recompute_reactions`)

### 10.1 Pe axa concertului, la fiecare 10 s (`reaction_timeline`)

Pentru fiecare fereastră de 10 s, de la 0 până la sfârșitul ultimei piese:

1. Se adună ferestrele din `media_windows` ale clipurilor plasate care cad în interval.
2. Componentele:
   - `volume` = media `crowd_volume`;
   - `singing` = media `singing`;
   - `motion` = media `motion` pe cadrele cu publicul;
   - `density` = câți participanți distincți au materiale (clipuri sau poze) în fereastră / câți participanți au materiale plasate la concert.
3. Fiecare componentă se normalizează pe concert: `(x − p5) / (p95 − p5)`, limitat la [0, 1].
4. `reaction = Σ wᵢ · componentăᵢ / Σ wᵢ`, doar pe componentele disponibile. Ponderile implicite (configurabile): volum 0,4 · cântat 0,3 · densitate 0,2 · mișcare 0,1.
5. Netezire cu medie mobilă centrată pe 3 ferestre (30 s). Rezultatul rămâne între 0 și 1 și e **relativ la restul serii**: aproape de 1 = printre cele mai intense momente ale concertului, aproape de 0 = printre cele mai liniștite. Nu se mai întinde la min–max, ca vârfurile să rămână comparabile (de exemplu 0,96 la Cluj, în studiul de caz).
6. `n_sources` = participanți distincți cu **clipuri cu sunet** în fereastră (pozele și clipurile fără sunet nu se numără). Încrederea: `high` ≥ 5 · `medium` 3–4 · `low` 1–2 · `none` 0. La `none`, `reaction` e `null`.

### 10.2 Pe piesă (`reactions`)

- `mean` = media reacției pe ferestrele piesei cu `n_sources ≥ 1`, ponderată cu `n_sources`;
- `peak`, `t_peak` = vârful și momentul lui;
- `n_clips`, `n_users` = clipuri și participanți distincți la piesă;
- `insufficient = n_users < 3`. Pentru aceste piese, raportul afișează „date insuficiente” în loc de scor.

**Declanșare:** după plasări (debounce 30 s), înainte de montajul `tour` și înainte de generarea raportului.

**Concertele demonstrative** (`data_label = 'demonstrativ'`) nu au materiale; reacțiile lor vin din seed ([02 §5.6](02-date-comune.md)). Pentru ele, recalcularea e dezactivată (butonul inactiv, endpoint-ul răspunde 409), altfel ar șterge curba demonstrativă.

## 11. Statusuri, job-uri și erori

`media.status`: `uploaded` → `processing` → `placed` | `unplaced` | `failed` | `duplicate`.

Codurile de eroare (`media.error`), afișate fanului în limbaj simplu:

| Cod | Mesaj pentru fan |
|---|---|
| `unsupported_format` | „Formatul fișierului nu e suportat.” |
| `corrupt_file` | „Fișierul pare deteriorat. Încearcă din nou.” |
| `no_audio` | „Clipul nu are sunet, așa că nu am putut afla momentul.” |
| `sync_low_confidence` | „Nu am recunoscut piesa. Clipul nu intră în montaj.” |
| `outside_concert` | „Clipul pare filmat înainte sau după concert.” |
| `too_long` | „Clipul are peste 5 minute. Încarcă doar bucata care te interesează.” |

Erorile de validare (`unsupported_format`, `corrupt_file`, `too_long`) dau `status = 'failed'`, fără reîncercare. `no_audio`, `sync_low_confidence` și `outside_concert` dau `unplaced`. Un job care eșuează din alt motiv se reîncearcă o dată (`attempts ≤ 2`), apoi rămâne `failed`, cu motivul vizibil tour managerului.

## 12. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| TMI-01 | Pregătirea pieselor: allin1 sau secțiuni manuale + beat-uri, salvate în `analysis.json` | P0 |
| TMI-02 | Pagina fanului cu consimțământ, alegere multiplă de fișiere și status pe fișier | P0 |
| TMI-03 | Încărcare directă în MinIO prin URL presemnat, cu limitele din §6 | P0 |
| TMI-04 | Încărcare pentru fotografi (`source = 'pro'`) | P0 |
| TMI-05 | Fișiere de pe iPhone: HEVC și HEIC, inclusiv din Safari pe iOS | P0 |
| TMI-06 | Pre-procesare: metadate fără GPS, proxy, audio, previzualizări | P0 |
| TMI-07 | Sincronizare audio cu piesa de referință, cu încredere calibrată | P0 |
| TMI-08 | Începutul pieselor introdus manual sau din seed | P0 |
| TMI-09 | Plasarea pozelor după ora capturii | P0 |
| TMI-10 | Semnalele P0 din §9: `blur`, `shake`, `exposure`, `quality`, `crowd_volume` | P0 |
| TMI-11 | `reaction_timeline` și `reactions` după §10 | P0 |
| TMI-12 | Status pe fișier vizibil fanului în cel mult 2 s | P0 |
| TMI-13 | Panoul de procesare pentru tour manager (§14) și ascunderea materialelor | P0 |
| TMI-14 | Detectarea duplicatelor după `sha256` | P1 |
| TMI-15 | Sincronizare cu ancoră pentru versiuni live diferite de studio | P1 |
| TMI-16 | Începutul pieselor estimat din clipuri | P1 |
| TMI-17 | Plasarea vizuală a pozelor fără oră de captură | P1 |
| TMI-18 | Semnalele P1 din §9: `singing`, `shot_type`, `faces`, `motion`, embedding | P1 |
| TMI-19 | Recalcularea incrementală a reacției, cu debounce | P1 |
| TMI-20 | Clipuri lungi împărțite în bucăți | P2 |
| TMI-21 | Corecția ceasului telefonului pentru poze | P2 |
| TMI-22 | Detectarea clipurilor care conțin piesa de studio, nu concertul (potrivire perfectă, fără public) | P2 |

## 13. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/uploads/presign` | fan (token) / membru | `{concert_id, filename, mime, size}` → `{media_id, put_url, expires_at}`; verifică consimțământul, limitele și `uploads_open` |
| POST | `/api/media/{media_id}/complete` | cel care a încărcat | confirmă încărcarea și pornește `ingest_media` (202) |
| GET | `/api/concerts/{concert_id}/ingest` | tour manager | cifrele procesării și acoperirea pe piese |
| GET | `/api/concerts/{concert_id}/media` | tour manager, artist | lista materialelor, cu filtre (`song_id`, `status`, `source`) |
| PATCH | `/api/media/{media_id}` | tour manager | `{hidden}` |
| PATCH | `/api/concerts/{concert_id}` | tour manager | `{uploads_open, status}`: deschide sau închide încărcarea, marchează concertul ca încheiat (`done`) |
| PUT | `/api/concerts/{concert_id}/performed` | tour manager | începutul pieselor (`start_t`), manual |
| POST | `/api/concerts/{concert_id}/recompute-reactions` | tour manager | recalculare la cerere |
| GET | `/api/concerts/{concert_id}/reactions` | membri cu acces la raport | `reaction_timeline` + `reactions` |
| POST | `/api/songs/{song_id}/reference` | tour manager | încarcă piesa de referință și pornește `analyze_song` |
| GET | `/api/events?concert_id=` | membru / fan (token) | SSE: schimbări de status pentru fișiere și job-uri |

## 14. Interfață

**Pagina fanului** (pe telefon): antetul concertului (artist, oraș, dată, în stilul turneului); consimțământul ([01](01-roluri-si-acces.md)); butonul mare „Alege clipuri și poze”; lista fișierelor, fiecare cu bară de progres și status („Se încarcă…”, „Se procesează…”, „Am găsit momentul: «Ecou», refrenul ✓”, sau mesajul de eroare din §11); butonul „Gata, fă-mi clipul”; link-ul „Șterge materialele mele”.

**Pagina fotografului:** încărcare prin drag & drop a multor fișiere, lista cu statusuri.

**Panoul de procesare** (tour manager):

- cifre: fani participanți, fișiere, procent sincronizat, poze plasate, erori;
- acoperirea pe piese: pentru fiecare piesă, câți participanți au filmat-o și câte secunde din ea sunt acoperite;
- tabelul materialelor, cu filtre, previzualizare și comutatorul „Ascunde”;
- formularul pentru începutul pieselor și butonul „Recalculează reacția”;
- comutatorul „Încărcare deschisă” și butonul „Concertul s-a încheiat”.

## 15. Criterii de acceptare

- [ ] Pe footage-ul de test, cel puțin 90% din clipurile cu muzică audibilă sunt plasate cu eroare ≤ 0,25 s față de `expected/offsets.json`.
- [ ] Clipul fără legătură cu concertul are `sync_confidence < 0,3`, status `unplaced` și nu apare în niciun EDL.
- [ ] Pozele cu oră de captură sunt plasate pe piesa corectă.
- [ ] O poză care conține coordonate GPS nu are niciun câmp GPS în `media.meta` după procesare.
- [ ] Un clip HEVC (`.mov`) și o poză HEIC încărcate din Safari pe iPhone sunt procesate fără erori.
- [ ] Același fișier încărcat de două ori primește `status = 'duplicate'`, fără o a doua analiză (P1).
- [ ] `reaction_timeline` acoperă tot concertul; ferestrele fără clipuri au `reaction = null` și `confidence = 'none'`.
- [ ] `reactions` are un rând pentru fiecare piesă cântată; piesele cu mai puțin de 3 participanți au `insufficient = true`.
- [ ] Procesarea unui clip de 30 s (pre-procesare + sincronizare + semnale P0) durează cel mult 60 s pe laptopul de demo. Timpii măsurați se notează în `README`.
- [ ] Fanul vede schimbarea statusului unui fișier în cel mult 2 s.

## 16. Cazuri limită

- **Clip fără sunet:** nu se poate sincroniza prin sunet. Dacă are oră de captură, devine `placed` cu o poziție aproximativă (`sync_method = 'exif'`, `sync_confidence = 0,4`): contează la densitatea publicului, dar nu intră în montaj (pragul e 0,6) și nici în `n_sources`. Fanul vede „Clipul nu are sunet: l-am plasat după ora filmării, dar nu intră în montaj”. Fără oră de captură, devine `unplaced`, cu eroarea `no_audio`.
- **Clip filmat înainte sau după concert:** `unplaced`, cu eroarea `outside_concert`.
- **Sunet distorsionat (prea tare):** încrederea scade; dacă rămâne sub 0,3, clipul e `unplaced`.
- **Slow motion sau timelapse:** durata nu corespunde sunetului real; clipul e `unplaced` (P2: detectare din metadate).
- **Clip care conține piesa de studio, nu concertul** (de exemplu videoclipul oficial): se potrivește perfect, dar nu are public; detectarea e P2 (TMI-22), până atunci tour managerul îl ascunde.
- **Materiale încărcate după generarea aftermovie-ului:** intră la următoarea generare; reacția se recalculează.
- **Același om de pe două telefoane:** contează ca doi participanți (limitare acceptată).
- **Concert fără începuturi de piese și fără ore de captură:** tour managerul le introduce manual (§14).

## 17. Ce nu intră

Camera în aplicație cu filtre (viitor), microfonul fix lângă pupitrul de sunet ca bază de reacție (viitor), înregistrarea de la mixer ca referință (viitor), procesare în timp real în timpul concertului, recunoaștere facială (niciodată).

## 18. Riscuri și variante de rezervă

| Risc | Varianta de rezervă |
|---|---|
| allin1 nu se instalează (NATTEN) sau e prea lent | secțiuni adnotate manual (`sections.json`) + beat-uri din librosa |
| Demucs e prea lent | `singing` dezactivat; ponderile se renormalizează automat |
| Versiunea live nu se potrivește cu piesa de studio | sincronizarea cu ancoră (§8.2) |
| Procesorul laptopului e prea lent | analiza la 2–3 fps în loc de 5; footage-ul de demo pre-procesat; doar semnalele P0 |
| Nivelul automat al microfonului de telefon strică volumul | normalizarea în cadrul clipului (§9); scorul e prezentat ca indicator, nu ca măsurătoare exactă |

## 19. Întrebări deschise

1. Ponderile reacției și pragurile de încredere se calibrează pe datele de test (orele 6–12); valorile din document sunt punctul de pornire.
2. Ce piese conține concertul live și cine notează ofseturile reale din `expected/offsets.json` (propunere: N1, după filmare).
