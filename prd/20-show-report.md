# TourMind · PRD 20 · Show Report

Raportul concertului, generat a doua zi pentru tour manager, artist și label.

| | |
|---|---|
| **Responsabil** | T2 |
| **Prioritate** | must have |
| **Depinde de** | [10](10-tour-memory-ingest.md) (`reaction_timeline`, `reactions`, `media`) · [11](11-tour-memory-montaj.md) (`renders`) · [22](22-crew-copilot.md) (`show_issues`) · [02](02-date-comune.md) (`ticket_sales`, `concerts`, `setlist_performed`) |
| **Folosit de** | [23](23-tour-radar.md) (reacțiile pe piese) · label |
| **Teste** | [T20](../teste/T20-show-report.md) |

## 1. Scop

După fiecare concert, raportul arată cum a reacționat publicul pe toată durata show-ului, ce piese au mers cel mai bine și ce probleme a avut echipa. Tot ce apare în raport vine din date: reacția măsurată din clipurile fanilor, biletele vândute și notițele echipei. Rezumatul scris de LLM folosește doar cifrele din raport.

## 2. Utilizatori

- **Tour managerul** generează raportul și îl citește primul.
- **Artistul** și **label-ul** îl văd ([01 §4](01-roluri-si-acces.md)). Artistul vede clipurile din momentele de vârf doar dacă au consimțământ opțional; label-ul nu vede clipurile fanilor, doar aftermovie-ul aprobat ([01 §5](01-roluri-si-acces.md)).
- **Echipa** nu are acces la raport (problemele raportate de ea apar însă în raport).

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| `reaction_timeline`, `reactions` | `show_reports.json` (schema `contracts/json/show_report.schema.json`) |
| `setlist_performed` | `show_reports.summary_text` |
| `media` (numărul de participanți, fișiere, procentul sincronizat) sau, pentru concertele demonstrative, `concerts.demo_stats` | pagina raportului |
| `ticket_sales`, capacitatea sălii | |
| `show_issues` | |
| `renders` (aftermovie aprobat, pentru momentul serii) | |
| `rider_checks` cu roșu rămase nerezolvate (P1) | |

## 4. Conținutul raportului

### 4.1 Antet și cifre

- Concertul: artist, turneu, oraș, sală, dată; eticheta **„date demonstrative”** când `data_label = 'demonstrativ'`.
- **Spectatori:** bilete vândute / capacitate, din `ticket_sales`.
- **Participanți Tour Memory:** fani distincți cu materiale încărcate, și ce procent din spectatori reprezintă.
- **Materiale:** clipuri și poze; procentul de clipuri sincronizate.
- **Acoperire:** procentul din minutele concertului cu cel puțin o sursă (`reaction_timeline.n_sources ≥ 1`).
- **Reacția medie a serii:** media `reactions.mean` pe piesele fără `insufficient`, cu pondere egală.

Pentru concertele demonstrative, care nu au materiale, participanții, clipurile, pozele și procentul sincronizat vin din `concerts.demo_stats` ([02 §5.6](02-date-comune.md)), cu aceeași etichetă „date demonstrative”.

### 4.2 Curba de energie

- Grafic liniar al `reaction_timeline.reaction` pe toată durata concertului (axa X în minute).
- **Banda de încredere:** zona din jurul curbei e mai lată acolo unde încrederea e mai mică (`low` > `medium` > `high`). Ferestrele fără surse (`none`) apar ca întrerupere a curbei, nu ca zero.
- Piesele apar ca benzi pe axa timpului, cu numele lor, din `setlist_performed`.
- **Cele 3 vârfuri** (puncte maxime locale, la cel puțin 60 s distanță, cu `n_sources ≥ 3`) sunt marcate și se pot da click. Click-ul deschide clipurile fanilor din acel moment, fiecare pornit exact de la secunda vârfului: pentru tour manager toate, pentru artist doar cele cu consimțământ opțional. Label-ul vede vârfurile, fără clipuri.

### 4.3 Reacția pe piese

Bare orizontale, în ordinea setlistului, cu valoarea fiecărei piese și o linie pentru media serii. Piesele cu `insufficient = true` apar gri, cu textul „date insuficiente” în loc de valoare.

### 4.4 Momentul serii

Vârful maxim al curbei cu `n_sources ≥ 3`: piesa, secțiunea de la mijlocul ferestrei vârfului, dacă piesa are secțiuni (de exemplu „refrenul piesei «Ecou»”), și minutul. Lângă el: aftermovie-ul aprobat, pornit de la acel moment dacă îl conține (EDL-ul spune ce momente ale concertului au intrat), sau, pentru tour manager și artist, clipul cu cea mai bună calitate din acel moment, după regulile de vizibilitate de mai sus.

### 4.5 Ce a mers și ce nu

- **Primele 3 piese** după `mean`, doar dintre cele fără `insufficient`.
- **Cele mai slabe 2 piese**, tot dintre cele fără `insufficient`. Dacă sunt consecutive în setlist, raportul o spune explicit („cântate una după alta”).

### 4.6 Problemele echipei

Lista din `show_issues` pentru concert, cu severitatea și ora. P1: verificările roșii din Rider Auditor care nu au fost marcate ca rezolvate.

### 4.7 Rezumatul pentru label

Un paragraf de cel mult 120 de cuvinte (§6).

### 4.8 Comparația cu concertul anterior (P2)

Pentru piesele comune, diferența de reacție față de concertul anterior al turneului.

## 5. Generarea (job `report_generate`)

1. **Declanșare:** butonul „Generează raportul” (tour manager, P0); automat după un `montage_tour` reușit (P1); automat la 09:00 a doua zi (P2).
2. Dacă reacțiile sunt mai vechi decât ultimul material plasat, se recalculează ([10 §10](10-tour-memory-ingest.md)); concertele demonstrative păstrează reacțiile din seed.
3. Codul agregă datele în JSON-ul raportului:

```json
{
  "concert": { "id": "…", "city": "Cluj-Napoca", "venue": "Hala Someș", "date": "2027-02-27", "data_label": "demonstrativ" },
  "kpis": { "tickets_sold": 1200, "capacity": 1200, "participants": 186, "participants_pct": 15.5,
            "clips": 412, "photos": 960, "synced_pct": 94.4, "coverage_pct": 79.9, "mean_reaction": 0.62 },
  "songs": [ { "position": 9, "title": "Ecou", "mean": 0.88, "peak": 0.96, "t_peak": 2710, "n_clips": 46, "n_users": 33, "insufficient": false } ],
  "moment_of_night": { "song": "Ecou", "section": "chorus", "t": 2710, "reaction": 0.96 },
  "top": ["Acasă", "Ecou", "Foc"], "weakest": ["Liniște", "Scrisoare"], "weakest_consecutive": true,
  "issues": [ { "time": "15:40", "severity": "major", "text": "Al treilea circuit de 32 A adus de sală abia la 15:40" },
              { "time": "16:42", "severity": "minor", "text": "Monitorul 3 a pocnit la soundcheck, schimbat" } ]
}
```

4. LLM-ul scrie rezumatul din acest JSON (§6).
5. Se salvează în `show_reports`. Raportul se poate regenera; versiunea nouă o înlocuiește pe cea veche în interfață.

## 6. Rezumatul (LLM)

- În română, cel mult 120 de cuvinte, ton profesional, fără superlative goale.
- Conține: sala și gradul de ocupare, cele mai puternice momente, punctul cel mai slab, problemele tehnice, **o singură** recomandare care decurge direct din date (de exemplu, separarea pieselor slabe consecutive).
- Folosește **doar** cifrele și numele din JSON. Nu inventează cauze („publicul era obosit”).
- **Verificarea cifrelor:** codul extrage toate numerele din rezumat și verifică că fiecare există în JSON (cu toleranța rotunjirii). La eșec: o reîncercare cu lista numerelor greșite; apoi un rezumat din șablon fix, completat din JSON.
- Fără LLM (indisponibil sau în modul demo fără rețea), se folosește direct șablonul.

## 7. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| SR-01 | Generarea la cerere și JSON-ul din §5 | P0 |
| SR-02 | Cifrele din §4.1, cu eticheta „date demonstrative” | P0 |
| SR-03 | Curba de energie cu piesele pe axă și ferestrele fără surse afișate ca întrerupere | P0 |
| SR-04 | Banda de încredere | P0 |
| SR-05 | Click pe vârf → clipurile din acel moment, pornite de la secunda potrivită | P0 |
| SR-06 | Reacția pe piese, cu „date insuficiente” | P0 |
| SR-07 | Momentul serii, primele 3 și cele mai slabe 2 piese | P0 |
| SR-08 | Problemele echipei din `show_issues` | P0 |
| SR-09 | Rezumatul LLM cu verificarea cifrelor și șablonul de rezervă | P0 |
| SR-10 | Generare automată după `montage_tour` | P1 |
| SR-11 | Verificările roșii nerezolvate din Rider Auditor | P1 |
| SR-12 | Export PDF | P2 |
| SR-13 | Comparația cu concertul anterior | P2 |
| SR-14 | Generare automată la 09:00 a doua zi | P2 |

## 8. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/concerts/{concert_id}/report` | tour manager | pornește `report_generate` (202) |
| GET | `/api/concerts/{concert_id}/report` | tour manager, artist, label | ultimul raport (JSON + rezumat) |
| GET | `/api/concerts/{concert_id}/moments?t={concert_t}` | tour manager; artist (doar materiale cu consimțământ opțional) | clipurile din jurul momentului `t`, cu ofsetul de pornire pentru fiecare |

## 9. Interfață

O singură pagină, de sus în jos: antetul cu cifrele (§4.1) → rezumatul (§4.7) → curba de energie (§4.2) → reacția pe piese (§4.3) → momentul serii (§4.4) → ce a mers și ce nu (§4.5) → problemele echipei (§4.6). Click pe un vârf deschide o fereastră cu clipurile momentului, pornite de la secunda potrivită. Pe telefon, graficele se pot derula orizontal.

## 10. Criterii de acceptare

Pe datele demonstrative pentru Cluj (`testdata/seed/reactions_ecou-cluj.json`):

- [ ] Reacția medie a serii este 0,62; momentul serii este refrenul piesei „Ecou”, la minutul 45 (`t = 2710`, reacție 0,96).
- [ ] Cele 3 vârfuri marcate sunt „Ecou” (`t = 2710`), „Acasă” (`t = 4680`) și „Foc” (`t = 2430`); acoperirea e 79,9%.
- [ ] Primele 3 piese sunt „Acasă” (0,90), „Ecou” (0,88) și „Foc” (0,81); cele mai slabe 2 sunt „Liniște” (0,29) și „Scrisoare” (0,33), marcate ca fiind consecutive.
- [ ] Spectatori: 1.200 / 1.200. Participanți: 186 (15,5%), 412 clipuri, 960 de poze, 94% din clipuri sincronizate (din `demo_stats`).
- [ ] Problemele echipei: al treilea circuit de 32 A adus la 15:40 și monitorul 3 schimbat la soundcheck.
- [ ] Eticheta „date demonstrative” e vizibilă.
- [ ] Fiecare număr din rezumat există în JSON-ul raportului (test automat pe 5 generări).

Pe concertul live (`ecou-demo`):

- [ ] Curba are întreruperi exact unde nu există clipuri; piesele cu mai puțin de 3 participanți apar cu „date insuficiente”.
- [ ] Click pe un vârf pornește clipurile la cel mult 1 s distanță de momentul vârfului.
- [ ] Contul `artist` nu primește clipurile personei `fara-promo`; contul `label` nu primește niciun clip de fan.

## 11. Cazuri limită

- **Niciun material încărcat:** raportul se generează fără secțiunile de reacție; rămân antetul (bilete), setlistul cântat și problemele echipei, cu mesajul „Nu există materiale de la public pentru acest concert”.
- **Concert demonstrativ** (Cluj): reacțiile și cifrele vin din seed, dar nu există clipuri. Vârfurile și momentul serii apar, iar în locul clipurilor scrie „Datele demonstrative nu au clipuri”. Demonstrația cu clipuri se face pe raportul concertului live.
- **Concert încă în desfășurare:** butonul de generare e inactiv până când tour managerul marchează concertul ca încheiat (`status = 'done'`, [10 §13](10-tour-memory-ingest.md)).
- **O piesă din setlistul planificat nu a fost cântată:** nu apare în raport (raportul folosește `setlist_performed`).
- **Toate piesele au „date insuficiente”:** nu se afișează primele 3 și cele mai slabe 2; rezumatul spune că datele nu ajung pentru o comparație.

## 12. Ce nu intră

Analiza sentimentului din comentariile de pe rețelele sociale, date de streaming, comparația între artiști diferiți.

## 13. Riscuri

| Risc | Răspuns |
|---|---|
| Rezumatul LLM inventează cifre sau cauze | verificarea automată a cifrelor + șablonul de rezervă (§6) |
| Puține materiale, scoruri instabile | banda de încredere, pragul de 3 participanți, întreruperile curbei |
| Graficul arată prea tehnic pentru label | rezumatul e primul, iar graficele au titluri care spun concluzia |

## 14. Întrebări deschise

1. Raportul ajunge automat la label sau doar după ce tour managerul îl marchează ca trimis? (propunere: automat la demo; în produs, după marcare)
