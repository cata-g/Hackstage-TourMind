# TourMind · PRD 01 · Roluri și acces

| | |
|---|---|
| **Responsabil** | T2 |
| **Prioritate** | must have |
| **Depinde de** | [02 · Date comune](02-date-comune.md) (`users`, `tour_members`, `fans`, `documents`) |
| **Folosit de** | toate PRD-urile |
| **Teste** | [T01](../teste/T01-roluri-si-acces.md) |

## 1. Scop

Fiecare persoană vede doar ce o privește. Fanii intră fără cont, din QR, și își dau acordul pentru materialele încărcate. Membrii turneului au cont și un rol pe fiecare turneu. Orice publicare, trimitere sau schimbare importantă trece prin aprobarea unui om.

## 2. Roluri

| Rol (`role`) | Cine e | Cum primește acces |
|---|---|---|
| `fan` | spectator la concert | QR-ul de la concert → pagina concertului → consimțământ → link personal; fără cont |
| `photographer` | fotograf sau videograf al concertului | cont cu rol pe turneu sau link de invitație pentru un concert |
| `crew` | tehnicieni, producție, logistică | cont cu rol pe turneu; day sheet-ul are și un link de partajare fără cont |
| `artist` | trupa sau artistul | cont cu rol pe turneu |
| `tour_manager` | organizează turneul | cont cu rol pe turneu; creează turneul și adaugă membrii |
| `label` | casa de discuri sau managementul | cont cu rol pe turneu, doar vizualizare |

Rolul e **pe turneu** (tabelul `tour_members`): aceeași persoană poate fi `crew` pe un turneu și `tour_manager` pe altul. Fanul nu e utilizator; e o sesiune legată de un concert (tabelul `fans`).

## 3. Autentificare

- **Membrii turneului:** email + parolă (hash bcrypt sau argon2), sesiune în cookie `httpOnly`, `Secure`, `SameSite=Lax`. La demo, conturile sunt create din seed (02 §6).
- **Fanul:** QR → `/c/{concert_code}` → acceptă consimțământul → primește un `fan_token` (32 de octeți aleatori, salvat în baza de date doar ca hash). Tokenul stă într-un cookie și într-un link personal `/f/{fan_token}`, afișat cu mesajul „Salvează link-ul ca să-ți găsești clipul și de pe alt dispozitiv”. Emailul e opțional, doar pentru notificarea „clipul tău e gata”.
- **Fotograful:** cont cu rol `photographer` (P0) sau link de invitație pentru un singur concert (P1).
- **Day sheet:** link de partajare doar pentru citire, `/d/{share_token}`, pentru oameni fără cont (șoferi, personalul sălii). Detalii în [22](22-crew-copilot.md).
- **Mod demo:** cu `DEMO_MODE=1`, header-ul are un comutator de rol (tour manager / artist / crew / label), ca prezentarea să treacă rapid prin ecrane. Comutatorul nu există în afara modului demo.

## 4. Permisiuni

Verificarea se face **pe server**, la fiecare endpoint (o dependență FastAPI care citește rolul din `tour_members`). Interfața doar ascunde ce nu e permis; nu e o barieră de securitate.

| Acțiune | Fan | Fotograf | Echipă | Artist | Tour manager | Label |
|---|---|---|---|---|---|---|
| Încarcă materiale la concert | ale lui, din QR | ale lui (sursă `pro`) | – | – | ✓ | – |
| Vede clipul personal și posterul | doar ale lui | – | – | – | – | – |
| Vede galeria concertului | – | doar ale lui | – | ✓, doar cu consimțământ opțional (§5) | ✓ | – |
| Ascunde un material | – | – | – | – | ✓ | – |
| Generează aftermovie, teaser, reels, carusel | – | – | – | – | ✓ | – |
| Aprobă materialele oficiale | – | – | – | ✓ dacă turneul o cere (§6) | ✓ | – |
| Vede rezultatele aprobate | – | – | – | ✓ | ✓ | ✓ |
| Show Report | – | – | – | vede | vede, generează | vede |
| Rider Auditor | – | – | vede | vede | ✓ | – |
| Day sheet | – | – | vede | vede | editează | – |
| Crew Copilot (chat) | – | – | ✓ | ✓ | ✓ | – |
| Raportează o problemă (`show_issues`) | – | – | ✓ | ✓ | ✓ | – |
| Tour Radar | – | – | – | vede, fără costuri | ✓, aprobă | vede, fără costuri |
| Tour Planner | – | – | – | vede sălile și orașele, fără costuri | ✓ | – |
| Documente restricționate (contracte, costuri, tarife) | – | – | – | – | ✓ | – |
| Membri și roluri | – | – | – | – | ✓ | – |

**Vizibilitatea documentelor** (`documents.visibility`): `team` = toți membrii turneului; `managers` = doar tour managerul. Crew Copilot caută numai în documentele pe care rolul utilizatorului le poate vedea ([22](22-crew-copilot.md)).

**Costurile** (costul total al concertului, comisioanele, pragul de break-even, bugetul, chiria sălii, tarifele echipei) sunt doar pentru tour manager. Pentru celelalte roluri, API-ul nu trimite aceste câmpuri deloc; nu e suficient să fie ascunse în interfață.

## 5. Consimțământ, confidențialitate și ștergere

**Textele de consimțământ** (draft, de verificat juridic înainte de lansarea reală):

- Obligatoriu: *„Am cel puțin 16 ani și sunt de acord ca TourMind să-mi prelucreze clipurile și pozele încărcate, ca să-mi creeze clipul personal de la acest concert și să măsoare, fără să mă identifice, reacția publicului.”*
- Opțional: *„Sunt de acord ca {artist} și echipa lui să folosească materialele mele în aftermovie-ul și în materialele oficiale ale turneului.”*
- Link: *„Cum folosim materialele tale”* → pagină scurtă: ce prelucrăm, cât păstrăm, cum ștergi, cui scrii.

**Reguli**

- Fără consimțământul obligatoriu nu se emite URL de încărcare.
- Consimțământul opțional se salvează separat, cu momentul acordării și versiunea textului (`fans.consent_promo`, `fans.consent_version`). **În materialele oficiale (aftermovie, teaser, reels, carusel) intră doar materialele cu consimțământ opțional.** Același lucru e valabil pentru cadrele altor fani folosite în clipul personal al cuiva.
- Pragul de 16 ani e cel implicit din GDPR pentru consimțământul digital; se confirmă juridic înainte de lansare.
- **Cine vede materialele:** galeria concertului și clipurile din momentele Show Report-ului arată artistului doar materialele cu consimțământ opțional. Tour managerul le vede pe toate, ca să poată modera; pagina „Cum folosim materialele tale” spune asta. Label-ul vede doar rezultatele aprobate.
- Datele GPS din EXIF nu se citesc în baza de date ([10 §7](10-tour-memory-ingest.md)). Din fișiere se păstrează doar data și ora capturii și modelul dispozitivului. Randările nu au metadate ([11 §10](11-tour-memory-montaj.md)).
- Nu există recunoaștere facială. Numărarea fețelor (fără identitate) se folosește doar pentru încadrare.
- **Ștergerea la cerere:** butonul „Șterge materialele mele” de pe pagina fanului șterge rândurile din `media`, ferestrele analizate, fișierele din MinIO și randările personale. Dacă un material fusese folosit într-o randare oficială aprobată, randarea primește marcajul `needs_rerender` și materialul nu mai intră la următoarea generare. Pagina de consimțământ spune clar că materialele deja publicate de artist nu pot fi retrase de pe rețelele sociale.
- **Oamenii filmați care nu și-au dat acordul:** pe paginile publice există link-ul „Raportează un material”, iar tour managerul poate ascunde sau șterge materialul (P1). Blur pe fețele din fundal: P2.
- **Păstrare (propunere pentru produs, nu se aplică la demo):** materialele fără consimțământ opțional se șterg la 30 de zile după concert; cele cu consimțământ, la 12 luni după finalul turneului, dacă fanul nu le șterge mai devreme.

## 6. Aprobări

| Ce | Cine propune | Cine aprobă | Ce se întâmplă după aprobare |
|---|---|---|---|
| Aftermovie, reels, carusel | Tour Memory | tour managerul; și artistul, dacă `tours.artist_approval_required = true` | devin descărcabile pentru publicare |
| Teaser + postare de promovare | Tour Radar | tour managerul, într-un singur pas pentru amândouă | teaserul se descarcă, textul se copiază; nu se postează automat |
| Setlist pentru orașul următor | Tour Radar | tour managerul | devine setlistul planificat al concertului |
| Email către sală | Rider Auditor | tour managerul, care îl copiază sau îl deschide în clientul de email | nu se trimite automat |
| Clip personal și poster | sistemul | nu are nevoie de aprobare | rămân private, doar pentru fan |

Deciziile despre materiale, postări și setlisturi se salvează în `approvals` ([02](02-date-comune.md)): cine, când, ce a modificat și, la respingere, motivul (`comment`). Pentru emailul către sală, statusul (copiat sau deschis în clientul de email) se salvează în `rider_emails`.

## 7. Moderare

- În montaj intră doar materialele sincronizate sigur (`sync_confidence ≥ 0,6`), deci clipurile fără legătură cu concertul sunt excluse automat.
- Tour managerul poate ascunde orice material (`media.hidden = true`). Un material ascuns nu mai intră în niciun montaj, dar rămâne în statistica de reacție (comportamentul publicului s-a întâmplat). Un material șters dispare și din statistică la următorul recalcul.

## 8. Ce vede fiecare rol în Tour Memory (propunere v1, de confirmat în echipă)

| Rol | Ce vede |
|---|---|
| Fan | pagina concertului din QR: încărcare, progres, butonul „Gata, fă-mi clipul”, clipul și posterul lui, descărcare, ștergere. Nu vede materialele altora |
| Fotograf | pagina de încărcare pentru concert, lista fișierelor lui și statusul fiecăruia |
| Artist | „Momentele serii”: galerie pe piese cu cele mai bune momente (doar materiale cu consimțământ opțional); aftermovie, teaser, reels cu status; aprobare, dacă turneul o cere. Fără statistici de procesare |
| Tour manager | tot ce vede artistul + procesarea (fani, fișiere, procent sincronizat, acoperirea pe piese), ascunderea materialelor, generarea rezultatelor, aprobarea, setările turneului (overlay, LUT, piesa pentru aftermovie) |
| Label | rezultatele aprobate și Show Report |
| Echipă | nimic din Tour Memory |

## 9. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| ROL-01 | Conturi cu email + parolă și sesiune în cookie | P0 |
| ROL-02 | Roluri pe turneu (`tour_members`), cu cele 6 roluri din §2 | P0 |
| ROL-03 | Verificarea permisiunilor pe server, la fiecare endpoint, după matricea din §4 | P0 |
| ROL-04 | Sesiune de fan din QR, cu consimțământul obligatoriu înainte de încărcare | P0 |
| ROL-05 | Consimțământul opțional salvat separat, cu moment și versiune; folosit ca filtru în montaj | P0 |
| ROL-06 | Link personal al fanului, funcțional și de pe alt dispozitiv; un token nu dă acces la datele altui fan | P0 |
| ROL-07 | Ștergerea materialelor fanului (rânduri + fișiere + randări personale) | P0 |
| ROL-08 | Link de day sheet doar pentru citire, fără cont | P0 |
| ROL-09 | Comutator de rol, doar în modul demo | P0 |
| ROL-10 | Vizibilitatea documentelor (`team` / `managers`) respectată la căutare și afișare | P0 |
| ROL-11 | Invitarea membrilor pe email, cu rol (la demo, membrii vin din seed) | P1 |
| ROL-12 | Link de invitație pentru fotograf, valabil pentru un concert | P1 |
| ROL-13 | Aprobarea artistului, configurabilă pe turneu | P1 |
| ROL-14 | „Raportează un material” pe paginile publice | P1 |
| ROL-15 | Marcajul `needs_rerender` când un material folosit e șters | P1 |
| ROL-16 | Blur pe fețele din fundal în materialele oficiale | P2 |

## 10. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| POST | `/api/auth/login` | oricine | autentificare membru |
| POST | `/api/auth/logout` | membru | închide sesiunea |
| GET | `/api/me` | membru | utilizatorul și rolurile pe turnee |
| POST | `/api/tours/{tour_id}/members` | tour manager | adaugă un membru cu rol |
| POST | `/api/fan/sessions` | public | `{concert_code, consent_processing, consent_promo, consent_version, email?}` → `{fan_token, fan_url}` |
| GET | `/api/fan/{fan_token}` | fanul | starea fanului: fișiere, statusuri, rezultate |
| DELETE | `/api/fan/{fan_token}` | fanul | șterge materialele și randările personale |
| POST | `/api/concerts/{concert_id}/photographer-invites` | tour manager | link de invitație pentru fotograf (P1) |
| POST | `/api/public/reports` | public | `{media_id \| render_id, reason, contact?}` (P1) |
| POST | `/api/demo/switch-role` | membru, doar cu `DEMO_MODE=1` | `{role}`: schimbă rolul sesiunii pentru prezentare; fără modul demo răspunde 404 |

Contractele exacte: `contracts/api/openapi.yaml`, generat din FastAPI.

## 11. Interfață

- **Login** simplu; după login, selectorul de turneu și insigna rolului în header.
- **Comutatorul de rol** (doar în modul demo), în header.
- **Pagina concertului pentru fani** `/c/{concert_code}`: numele turneului, orașul, data; cele două bife de consimțământ; link-ul „Cum folosim materialele tale”; apoi încărcarea ([10](10-tour-memory-ingest.md)).
- **Pagina personală a fanului** `/f/{fan_token}`: progres, rezultat ([11](11-tour-memory-montaj.md)), „Șterge materialele mele” cu confirmare.
- **Membrii turneului** (tour manager): listă, rol, invitare.

## 12. Criterii de acceptare

- [ ] Un cont `crew` primește 403 la endpoint-urile de administrare Tour Memory și la orice endpoint cu costuri (test automat).
- [ ] Conturile `artist` și `label` văd Tour Radar și Tour Planner fără câmpuri de cost în răspunsul API (nu doar ascunse în interfață).
- [ ] Un cont `artist` nu vede în galerie și în momentele Show Report-ului materialele fără consimțământ opțional.
- [ ] Fără consimțământul obligatoriu, cererea de URL presemnat primește 403.
- [ ] Link-ul `/f/{fan_token}` deschis pe alt browser arată aceleași fișiere; tokenul altui fan nu dă acces (404, fără a confirma existența).
- [ ] După „Șterge materialele mele”: rândurile din `media` și `media_windows` ale fanului nu mai există, iar obiectele lui din MinIO au fost șterse (verificat cu clientul MinIO).
- [ ] Un material fără consimțământ opțional nu apare în niciun EDL de tip `tour` (test pe datele de test, cu persona `fara-promo` din 02 §6).
- [ ] Link-ul de day sheet funcționează fără login și nu permite editarea.
- [ ] Comutatorul de rol nu apare și endpoint-ul lui răspunde 404 când `DEMO_MODE` lipsește.

## 13. Ce nu intră

SSO, autentificare în doi pași, organizații cu mai mulți utilizatori și facturare, editor granular de permisiuni, texte juridice finale.

## 14. Riscuri

| Risc | Răspuns |
|---|---|
| Permisiuni verificate doar în frontend | o singură dependență FastAPI pentru toate rutele + testele din §12 |
| Textele de consimțământ nu sunt validate juridic | marcate „draft” în cod și în pitch; review juridic înainte de orice lansare reală |
| Fanul pierde link-ul personal | cookie pe dispozitiv + email opțional pentru notificare |

## 15. Întrebări deschise

1. Aprobarea artistului e implicit activă sau nu? (propunere: inactivă la demo, activă implicit în produs)
2. Artistul și label-ul văd costurile și break-even-ul? (propunere: nu, doar tour managerul; §4)
3. Perioadele de păstrare din §5 se confirmă juridic.
4. Ecranele pe roluri din §8 se confirmă în echipă înainte de mock-urile de interfață.
