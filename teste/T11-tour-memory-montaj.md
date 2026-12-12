# TourMind · Teste · T11 · Tour Memory · montaj

| | |
|---|---|
| **PRD** | [11 · Tour Memory · montaj](../prd/11-tour-memory-montaj.md) |
| **Responsabil** | T1 |
| **Date** | footage-ul procesat al concertului live ([D05 §3](../date-de-test/D05-concert-live-si-asseturi.md)), asset-urile ([D05 §5](../date-de-test/D05-concert-live-si-asseturi.md)), concertele țintă ([D01 §1.3](../date-de-test/D01-turneu-sali-bilete.md)) |

Testele pornesc de la baza cu footage-ul deja procesat (`make seed-processed`, [T00 §4](T00-strategie.md)). Regizorul folosește `FakeLLM`, în afară de testele L.

## 1. Clipul personal și posterul

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-01 | TMM-01, TMM-02 | I | P0 | `POST /api/fan/{token_ana}/finish` | `montage_fan` trece prin nodurile din [11 §4](../prd/11-tour-memory-montaj.md), în ordine; clip de 30–60 s, 1080 × 1920, 30 fps, H.264 + AAC; din EDL, cel puțin 60% din durată e din materialele Anei; un singur cântec |
| TC-TMM-02 | TMM-01 | I | P0 | `finish` cu un fișier al Anei încă în procesare | jobul așteaptă terminarea (cel mult 10 minute), apoi folosește ce s-a plasat; un al doilea `finish` după încărcări noi înlocuiește clipul vechi |
| TC-TMM-03 | TMM-02, TMM-09 | I | P0 | Momentele tăieturilor din clipul Anei, comparate cu downbeat-urile din `analysis.json` | fiecare tăietură e pe un downbeat, ± 1 cadru |
| TC-TMM-04 | TMM-03 | I | P0 | Posterul Anei | JPG 1080 × 1350, pe șablonul turneului; conține numele turneului, orașul și data; poza folosită e cea mai bună poză a Anei (calitate, fețe) |
| TC-TMM-05 | TMM-02, TMM-09 | M | P0 | Clipul Anei, urmărit cadru cu cadru la 3 momente marcate (lovituri de tobă, aplauze) | decalajul imagine–sunet e de cel mult 2 cadre; overlay-ul și cardul final se văd |
| TC-TMM-06 | TMM-01 | P | P0 | De la „Gata” la clipul gata, pentru 3 clipuri de cel mult 60 s, pe laptopul de demo | cel mult 5 minute; timpul se notează în `README` |

## 2. Candidații și consimțământul

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-07 | TMM-04 | U | P0 | Candidați sintetici: ascuns; clip cu `sync_confidence` 0,59; poză plasată cu 0,49; `quality` 0,34; poză `pro` neplasată | toți sunt excluși, cu excepția pozei `pro` neplasate, care intră doar în aftermovie, varianta lungă a teaserului și carusel |
| TC-TMM-08 | TMM-04 | I | P0 | EDL-urile pentru aftermovie, teaser, clipul personal al Anei și clipul personal al personei `fara-promo` | materialele `fara-promo` nu apar în EDL-urile `tour` și nici în clipul Anei; apar în clipul ei personal |
| TC-TMM-09 | TMM-04 | I | P0 | Tour managerul ascunde un clip al lui Mihai, apoi regenerează aftermovie-ul și clipul Anei | clipul ascuns nu apare în niciun EDL nou |

## 3. Regizorul, validarea și varianta pe reguli

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-10 | TMM-05 | U | P0 | Inputul regizorului pentru clipul Anei | validează cu `director_input.schema.json`; cel mult 5 candidați pe slot; nu conține nume sau emailuri de persoane, doar ID-uri |
| TC-TMM-11 | TMM-05 | L | P0 | Modelul real, de 5 ori, pe inputul Anei | răspuns valid după `director_output.schema.json` și fără încălcări blocante (V1–V6) în cel puțin 4 din 5 rulări, fără reîncercare |
| TC-TMM-12 | TMM-06 | U | P0 | Câte un răspuns construit să încalce fiecare regulă V1–V7 | V1–V6 sunt raportate ca blocante, V7 ca avertisment, fiecare cu slotul sau materialul în cauză |
| TC-TMM-13 | TMM-06, TMM-07 | I | P0 | `FakeLLM` răspunde invalid de două ori | o singură reîncercare, cu erorile trimise înapoi; apoi varianta pe reguli; randarea se termină; `edl.fallback_used = true`, raportul validării în `edl.validation` |
| TC-TMM-14 | TMM-07 | U | P0 | Varianta pe reguli pe inputurile din testele de mai sus, rulată de 3 ori | rezultat identic la fiecare rulare, sub 1 s, fără încălcări V3–V6 |

## 4. Sunetul și randarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-15 | TMM-08 | I | P0 | Segmentul Anei, cu toate clipurile `audio_song` la încredere ≥ 0,8; apoi același segment cu un clip la 0,7 | primul caz: sunetul e piesa de studio; al doilea: sunetul celui mai bun clip de fan care acoperă tot segmentul |
| TC-TMM-16 | TMM-08 | I | P0 | Analiza de loudness (`ffmpeg -af ebur128`) pe clipul Anei, aftermovie și teaser | −14 LUFS integrat (± 1), vârf real cel mult −1 dBTP |
| TC-TMM-17 | TMM-09 | I | P0 | Bucățile tăiate pentru clipul Anei și pentru aftermovie | sunt tăiate din originale (rezoluția sursei, nu cea a proxy-ului); 9:16 din orizontal = decupaj centrat; 16:9 din vertical = clipul la mijloc pe fundal blurat; bucățile se șterg după randare |
| TC-TMM-18 | TMM-14 | I | P0 | `ffprobe` pe toate rezultatele | niciun tag de dată sau de locație (`creation_time`, `location`, `com.apple.quicktime.*`) |

## 5. Rezultatele oficiale și aprobarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-19 | TMM-10 | I | P0 | `POST /api/concerts/{ecou-demo}/outputs` cu `aftermovie` | 150–210 s, 1920 × 1080; coloana sonoră e `tours.aftermovie_song_id`, cu fade de 1 s; cel puțin 5 participanți distincți (toți cei cu consimțământ: Ana, Mihai, Ioana, Radu, fotograful); `status = 'draft'` |
| TC-TMM-20 | TMM-11 | I | P0 | `outputs` cu `teaser` și `target_concert_id = ecou-brasov` | 15 s, 1080 × 1920; momentul serii din cel puțin 2 unghiuri (12 s), apoi cardul final de 3 s cu „Brașov · 20 martie 2027” și „Bilete: în bio”; sunetul e cel al momentului, după regulile sunetului live din [11 §9](../prd/11-tour-memory-montaj.md) |
| TC-TMM-21 | TMM-11 | U | P0 | Alegerea cardului final pentru ultimul concert al turneului | când nu mai există concert după cel sursă, cardul e „Mulțumim, {oraș}!” |
| TC-TMM-22 | TMM-12 | A | P0 | Pe aftermovie: descărcare înainte de aprobare; `reject` fără `comment`; `reject` cu comentariu; `regenerate`; `approve` | 403; 400; rândul din `approvals` are `comment`; EDL și randare noi, cea veche rămâne în istoric; după aprobare, descărcarea merge pentru tour manager, artist și label |
| TC-TMM-23 | TMM-13 | E | P0 | Pagina rezultatului Anei, pe telefon; pagina rezultatelor pentru tour manager | playerul pornește fără sunet, cu butonul de sunet; „Descarcă clipul”, „Descarcă posterul”, „Trimite”, „Fă-l din nou”, „Șterge materialele mele”; la tour manager, câte un card pe rezultat, cu status și acțiunile din [11 §16](../prd/11-tour-memory-montaj.md) |

## 6. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-TMM-24 | TMM-15 | I | P1 | `outputs` cu `reel` | cel mult 6 reels, fiecare pe un refren, 15–30 s; cel puțin 2 participanți acolo unde există |
| TC-TMM-25 | TMM-16 | I | P1 | `outputs` cu `carousel` | 10 imagini 1080 × 1350, doar cu consimțământ, cu prioritate pentru fotograf; similaritatea între oricare două sub 0,9 |
| TC-TMM-26 | TMM-17 | I | P1 | Un cadru cu `shake > 0,5`; un cadru oarecare înainte și după LUT | cadrul stabilizat are mișcarea globală mai mică; statisticile de culoare se schimbă după LUT |
| TC-TMM-27 | TMM-18 | I | P1 | Decupajul 9:16 al unui cadru orizontal cu o față în treimea din stânga | fața e în zona centrală (60%) a cadrului 9:16 |
| TC-TMM-28 | TMM-19 | I | P1 | Un refren cu poze, în aftermovie | „photo dump”: o poză pe bătaie, toate pe bătăi |
| TC-TMM-29 | TMM-20 | I | P1 | Un segment pe care niciun clip nu-l acoperă singur | sunetul a două clipuri, legat cu crossfade de 200 ms pe un downbeat |
| TC-TMM-30 | TMM-21 | I | P1 | Clipul Anei gata (Ana are email) | în Mailpit, emailul cu subiectul „Clipul tău de la Artist X · {oraș} e gata” și link-ul personal |
| TC-TMM-31 | TMM-22 | I | P1 | Un fan nou care încarcă doar poze din `live-1` | clip personal din poze, cu Ken Burns, pe refrenul piesei |
| TC-TMM-32 | TMM-23 | I | P1 | `outputs` cu teaserul lung pentru `ecou-brasov` | cel mult 30 s; vârfuri din piese diferite, la cel puțin 30 s distanță; momentul serii la final; coloana sonoră |

<!-- acoperire -->
## 7. Acoperire

Cerințe P0 și P1: 23, toate acoperite de cel puțin un test. Cerințe P2: 1, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| TMM-01 | P0 | TC-TMM-01, TC-TMM-02, TC-TMM-06 |
| TMM-02 | P0 | TC-TMM-01, TC-TMM-03, TC-TMM-05 |
| TMM-03 | P0 | TC-TMM-04 |
| TMM-04 | P0 | TC-TMM-07, TC-TMM-08, TC-TMM-09 |
| TMM-05 | P0 | TC-TMM-10, TC-TMM-11 |
| TMM-06 | P0 | TC-TMM-12, TC-TMM-13 |
| TMM-07 | P0 | TC-TMM-13, TC-TMM-14 |
| TMM-08 | P0 | TC-TMM-15, TC-TMM-16 |
| TMM-09 | P0 | TC-TMM-03, TC-TMM-05, TC-TMM-17 |
| TMM-10 | P0 | TC-TMM-19 |
| TMM-11 | P0 | TC-TMM-20, TC-TMM-21 |
| TMM-12 | P0 | TC-TMM-22 |
| TMM-13 | P0 | TC-TMM-23 |
| TMM-14 | P0 | TC-TMM-18 |
| TMM-15 | P1 | TC-TMM-24 |
| TMM-16 | P1 | TC-TMM-25 |
| TMM-17 | P1 | TC-TMM-26 |
| TMM-18 | P1 | TC-TMM-27 |
| TMM-19 | P1 | TC-TMM-28 |
| TMM-20 | P1 | TC-TMM-29 |
| TMM-21 | P1 | TC-TMM-30 |
| TMM-22 | P1 | TC-TMM-31 |
| TMM-23 | P1 | TC-TMM-32 |
| TMM-24 | P2 | fără test la hackathon |
