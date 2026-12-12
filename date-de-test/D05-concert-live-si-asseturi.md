# TourMind · Date de test · D05 · Concertul live, piesele de referință, asset-urile și orașele

| | |
|---|---|
| **Responsabili** | N2 (footage, asset-uri) · N1 (piesele de referință, ofseturile, orașele) |
| **Fișiere** | `footage/*`, `reference/*`, `expected/offsets.json`, `assets/*`, `cities/*.md` |
| **Teste** | [T10](../teste/T10-tour-memory-ingest.md), [T11](../teste/T11-tour-memory-montaj.md), [T20](../teste/T20-show-report.md), [T01](../teste/T01-roluri-si-acces.md), [T24](../teste/T24-tour-planner.md) |

## 1. Concertul live (`ecou-demo`)

Singurul set de date reale: o interpretare filmată simultan de 6 persoane, din unghiuri diferite. Din ea ies clipurile personale, aftermovie-ul, teaserul și raportul cu clipuri.

**Acorduri, înainte de orice filmare sau folosire:**

- acordul scris al trupei pentru filmare și pentru folosirea materialelor în demo;
- acordul celor care apar recognoscibil în cadre;
- drepturile clarificate pentru piesele de studio folosite ca referință și ca coloană sonoră (acord scris de la artist sau de la label).

Dacă footage-ul vine de la organizatori sau de la un artist partener, acordul lor trebuie să acopere aceleași trei lucruri. Fără acord, materialul nu intră în `testdata/` ([00 §9](../prd/00-overview.md)).

## 2. Piesele de referință (`reference/`)

| Fișier | Conținut |
|---|---|
| `live-1.wav`, `live-2.wav` | versiunile de studio ale celor două piese filmate (WAV, orice frecvență; se convertesc la analiză) |
| `live-1.sections.json`, `live-2.sections.json` | secțiunile adnotate manual de N1, ascultând piesa, în formatul din [02 §5.5](../prd/02-date-comune.md) |
| `ecou.sections.json` | secțiunile piesei fictive Ecou (fără audio), pentru „refrenul piesei «Ecou»” din raportul de la Cluj |

`ecou.sections.json`:

```json
{ "bpm": 124, "sections": [
  {"start": 0.0, "end": 12.4, "label": "intro"}, {"start": 12.4, "end": 41.2, "label": "verse"},
  {"start": 41.2, "end": 70.1, "label": "chorus"}, {"start": 70.1, "end": 99.0, "label": "verse"},
  {"start": 99.0, "end": 127.9, "label": "chorus"}, {"start": 127.9, "end": 156.8, "label": "bridge"},
  {"start": 156.8, "end": 200.2, "label": "chorus"}, {"start": 200.2, "end": 270.0, "label": "outro"} ] }
```

## 3. Footage-ul (`footage/{persona}/`)

Toate fișierele se transferă ca originale (cablu, AirDrop, Google Drive), **nu prin WhatsApp**, cu o singură excepție, marcată mai jos. Ceasurile telefoanelor sunt automate; ceasul camerei fotografului se potrivește cu ora telefonului înainte de concert.

| Persona | `persona.json` | Ce filmează la `live-1` | La `live-2` | Fișiere speciale, pentru teste |
|---|---|---|---|---|
| `ana` | `consent_promo: true`, `email: "ana@exemplu.ro"` | 3 clipuri de 20–40 s (unul în primul refren), 8 poze | 1 clip | clipurile sunt `.mov` HEVC de pe iPhone; o poză HEIC; o poză cu locația GPS activată |
| `mihai` | `consent_promo: true` | un clip de cel puțin 90 s care acoperă primul refren (ancora), 1 clip în refren | 1 clip | o poză primită prin WhatsApp (fără metadate) |
| `ioana` | `consent_promo: true` | 2 clipuri în refren, 4 poze | – | un clip filmat cu sunetul oprit |
| `radu` | `consent_promo: true` | 2 clipuri, unul în primul refren | – | un clip cu alt sunet, fără legătură cu concertul; un clip de peste 5 minute |
| `fara-promo` | `consent_promo: false` | 2 clipuri în refren, 2 poze | – | – |
| `_pro` | – (contul `foto@tourmind.demo`, sursa `pro`) | 2 clipuri orizontale de pe marginea scenei, unul în primul refren; 10 poze JPG | – | un clip de 6 minute, peste ambele piese |

Rezultă: primul refren din `live-1` e filmat de toți cei 6 participanți (încredere `high`); la `live-2` filmează doar 2, deci piesa apare cu „date insuficiente”.

**Ce trebuie să iasă pentru fișierele speciale:**

| Fișier | `status` | `sync_method` | Eroare | Intră în montaj |
|---|---|---|---|---|
| clipurile HEVC ale Anei | `placed` | `audio_song` | – | da |
| poza HEIC a Anei | `placed` | `exif` | – | da |
| poza cu GPS a Anei | `placed` | `exif` | – (fără GPS în `media.meta`) | da |
| poza lui Mihai din WhatsApp | `unplaced` (P0); `placed` prin `visual` doar dacă trece pragurile (P1) | – / `visual` | – | doar dacă e plasată |
| clipul Ioanei fără sunet | `placed`, `sync_confidence = 0,4` | `exif` | – | nu |
| clipul lui Radu cu alt sunet | `unplaced` | – | `sync_low_confidence` | nu |
| clipul lui Radu de peste 5 minute | `failed` | – | `too_long` | nu |
| clipul fotografului de 6 minute | acceptat (fără `too_long`); `unplaced` până la împărțirea clipurilor lungi (P2) | – | – | nu |
| un clip al Anei încărcat de două ori | `duplicate` (P1) | – | – | o singură dată |

## 4. Ofseturile reale (`expected/offsets.json`)

N1 notează pentru fiecare clip momentul din piesă la care începe, aliniind sunetul clipului cu piesa de studio într-un editor audio (de exemplu Audacity), cu precizie de 0,05 s. Clipurile fără muzică au `song: null`. Pozele au doar piesa în care au fost făcute.

```json
[ { "file": "ana/IMG_4521.MOV", "song": "live-1", "offset_in_song_s": 63.40 },
  { "file": "ana/IMG_4530.HEIC", "song": "live-1" },
  { "file": "radu/strada.mp4", "song": null } ]
```

## 5. Asset-urile turneului (`assets/`, de la N2)

Aici e permis AI-ul generativ ([00 §6](../prd/00-overview.md), principiul 2).

| Fișier | Format | Detalii |
|---|---|---|
| `overlay_9x16.png` | PNG transparent, 1080 × 1920 | numele turneului sus; zona centrală (80%) liberă |
| `overlay_16x9.png` | PNG transparent, 1920 × 1080 | la fel |
| `lut.cube` | LUT 3D, 33 × 33 × 33 | culoarea campaniei, subtilă |
| `intro_9x16.mp4`, `intro_16x9.mp4` | H.264, 30 fps, cel mult 3 s, fără sunet | animație cu numele turneului |
| `card_final_9x16.png`, `card_final_16x9.png` | PNG | fundalul cardului final, cu zona textului liberă |
| `poster_sablon.png`, `poster_sablon.json` | PNG 1080 × 1350 și pozițiile textelor | `{"photo": {"x": 60, "y": 60, "w": 960, "h": 900}, "tour": {"x": 60, "y": 1000, "size": 64}, "city_date": {"x": 60, "y": 1090, "size": 40}, "color": "#FFFFFF"}` |
| `fonts/*.ttf` | fonturi cu licență OFL | fontul campaniei |

Cheile din `tours` (`overlay_key`, `lut_key`, `intro_key`, `outro_key`, `poster_template_key`) trimit la aceste fișiere; `outro_key` e cardul final.

## 6. Cardurile de oraș (`cities/{city}.md`, doar pentru Tour Planner)

Câte un card pentru Cluj-Napoca, Iași, Brașov și Timișoara, cercetat de N1. **Fiecare cifră și fiecare metodă de promovare are sursa ei**; un text pregătit cu AI se verifică pe sursă înainte să intre în card. Agentul nu adaugă nimic peste card ([24 §4](../prd/24-tour-planner.md)).

```markdown
# Brașov
- Populație: {valoare} (sursa: INS, recensământul din 2021, {link})
- Publicul: {observație} (sursa: {link})
- Promovare:
  - {metodă} · de ce: {motiv} · sursa: {link}
- Orașe vecine: {oraș} · {km} · {minute cu mașina}
```
