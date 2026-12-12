# TourMind · Teste · T01 · Roluri și acces

| | |
|---|---|
| **PRD** | [01 · Roluri și acces](../prd/01-roluri-si-acces.md) |
| **Responsabil** | T2 |
| **Date** | conturile de demo ([02 §6.3](../prd/02-date-comune.md)), footage-ul și personele ([D05 §3](../date-de-test/D05-concert-live-si-asseturi.md)), contractul ([D02 §6](../date-de-test/D02-rider-si-documente.md)) |

Tipurile de test (U, I, A, E, L, M, P) sunt explicate în [T00 §2](T00-strategie.md).

## 1. Autentificare și roluri

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-ROL-01 | ROL-01 | A | P0 | `POST /api/auth/login` cu `tm@tourmind.demo` și parola din `.env`; `GET /api/me`; `POST /api/auth/logout`; din nou `GET /api/me` | login 200, cookie `httpOnly`, `Secure`, `SameSite=Lax`; `/api/me` arată rolul `tour_manager` pe turneul Ecou; după logout, 401 |
| TC-ROL-02 | ROL-01 | I | P0 | Se citește `users.password_hash` pentru conturile din seed; login cu parolă greșită și cu un email inexistent | hash bcrypt (`$2b$`) sau argon2 (`$argon2`), niciodată parola în clar; ambele încercări greșite dau 401 cu același mesaj |
| TC-ROL-03 | ROL-02 | I | P0 | Se creează un turneu de test în care `crew@` e `tour_manager`; `crew@` cere același endpoint de tour manager pe ambele turnee | pe turneul de test 200, pe Ecou 403: rolul vine din `tour_members`, pentru turneul cererii |
| TC-ROL-04 | ROL-03 | A | P0 | Test parametrizat: fiecare rând din matricea [01 §4](../prd/01-roluri-si-acces.md) × fiecare rol, pe endpoint-ul acțiunii | codul de răspuns e cel din matrice (2xx sau 403) pentru toate perechile |
| TC-ROL-05 | ROL-03 | A | P0 | `crew@` cere `POST /api/concerts/{ecou-demo}/outputs`, `PATCH /api/media/{id}`, `PATCH /api/concerts/{ecou-brasov}/costs`, `GET /api/concerts/{ecou-brasov}/budget` | 403 la toate |
| TC-ROL-06 | ROL-03 | A | P0 | `artist@` și `label@` cer `GET /api/tours/{ecou}/radar` și `GET /api/concerts/{ecou-brasov}/radar`; `artist@` cere și `GET /api/venues/{arena-tampa}` | 200; JSON-ul, verificat recursiv, nu conține cheile `cost_total_ron`, `fees_pct`, `net_price`, `break_even`, `rent_price_ron` |
| TC-ROL-07 | ROL-03 | A | P0 | `artist@`, `tm@` și `label@` cer `GET /api/concerts/{ecou-demo}/media` și `GET /api/concerts/{ecou-demo}/moments?t={vârful}` | artistul nu primește niciun material al personei `fara-promo`; tour managerul le primește pe toate; label-ul primește 403 |

## 2. Fanul și consimțământul

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-ROL-08 | ROL-04 | A | P0 | `POST /api/fan/sessions` pe `ecou-demo` fără `consent_processing`; apoi `POST /api/uploads/presign` fără sesiune validă | sesiunea nu se creează (422); presign dă 403 |
| TC-ROL-09 | ROL-04, ROL-05 | E | P0 | Pe `/c/ecou-demo`, viewport iPhone (WebKit): un fan bifează doar consimțământul obligatoriu; un al doilea fan le bifează pe amândouă | primul: `consent_promo = false`, `consent_promo_at` gol; al doilea: `true`, cu momentul acordării; ambii au `consent_processing_at` și `consent_version` |
| TC-ROL-10 | ROL-05 | I | P0 | Footage-ul de test procesat, apoi `montage_tour` pentru aftermovie și teaser | niciun material al personei `fara-promo` în EDL-urile de tip `tour` (detaliat în [T11](T11-tour-memory-montaj.md)) |
| TC-ROL-11 | ROL-06 | E | P0 | Ana deschide `/f/{fan_token}` într-un context de browser nou, fără cookie | vede aceleași fișiere și aceleași rezultate |
| TC-ROL-12 | ROL-06 | A | P0 | Cu cookie-ul Anei: `GET /api/fan/{token_mihai}`, `GET /api/renders/{clipul_personal_al_lui_mihai}/download`; apoi un token inventat | 404 la toate, cu același corp de răspuns |
| TC-ROL-13 | ROL-07 | I | P0 | Ioana apasă „Șterge materialele mele” (`DELETE /api/fan/{token}`) | nu mai există rânduri în `media`, `media_windows` și randări personale pentru ea; în MinIO nu mai există niciun obiect cu ID-urile ei în `raw`, `derived` și `renders` (verificat prin listare) |

## 3. Link-uri, modul demo, documente

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-ROL-14 | ROL-08 | A | P0 | `GET /api/public/daysheet/{share_token}` fără cookie; `PUT /api/concerts/{ecou-cluj}/daysheet` fără sesiune | citirea dă 200, fără contactele `managers`; scrierea dă 401 |
| TC-ROL-15 | ROL-09 | A | P0 | Fără `DEMO_MODE`: `POST /api/demo/switch-role`; se caută comutatorul în pagina dashboard-ului | 404; comutatorul lipsește |
| TC-ROL-16 | ROL-09 | E | P0 | Cu `DEMO_MODE=1`: comutatorul trece prin tour manager → artist → crew → label | ecranele urmează matricea [01 §4](../prd/01-roluri-si-acces.md) (de exemplu, label-ul nu vede Rider Auditor), iar serverul aplică rolul ales |
| TC-ROL-17 | ROL-10 | A | P0 | `crew@` cere `GET /api/documents/{contract_hala_somes}/file` și întreabă Crew Copilot „Care e onorariul trupei pentru Cluj?”; `tm@` face la fel | echipa: 403 la fișier, „nu găsesc” la întrebare; tour managerul: URL presemnat și răspunsul cu „40.000”, cu citare din contract |

## 4. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-ROL-18 | ROL-11 | A | P1 | `tm@` invită `nou@exemplu.ro` cu rolul `crew` (`POST /api/tours/{ecou}/members`) | membrul apare în `tour_members`; în Mailpit există emailul de invitație |
| TC-ROL-19 | ROL-12 | E | P1 | `tm@` creează o invitație de fotograf pentru `ecou-demo`; cu link-ul se încarcă o poză; se încearcă același link pe `ecou-cluj` | poza are `source = 'pro'`; pe alt concert, 403 |
| TC-ROL-20 | ROL-13 | A | P1 | Cu `artist_approval_required = true`, tour managerul aprobă aftermovie-ul | descărcarea rămâne 403 până aprobă și artistul; după ambele aprobări, 200 |
| TC-ROL-21 | ROL-14 | A | P1 | `POST /api/public/reports` cu un `render_id` și un motiv | raportul apare la tour manager, cu acțiunea de ascundere a materialului |
| TC-ROL-22 | ROL-15 | I | P1 | Un aftermovie aprobat conține un clip al Ioanei; Ioana își șterge materialele; tour managerul regenerează | randarea veche are `needs_rerender`; noul EDL nu conține materialele ei |

<!-- acoperire -->
## 5. Acoperire

Cerințe P0 și P1: 15, toate acoperite de cel puțin un test. Cerințe P2: 1, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| ROL-01 | P0 | TC-ROL-01, TC-ROL-02 |
| ROL-02 | P0 | TC-ROL-03 |
| ROL-03 | P0 | TC-ROL-04, TC-ROL-05, TC-ROL-06, TC-ROL-07 |
| ROL-04 | P0 | TC-ROL-08, TC-ROL-09 |
| ROL-05 | P0 | TC-ROL-09, TC-ROL-10 |
| ROL-06 | P0 | TC-ROL-11, TC-ROL-12 |
| ROL-07 | P0 | TC-ROL-13 |
| ROL-08 | P0 | TC-ROL-14 |
| ROL-09 | P0 | TC-ROL-15, TC-ROL-16 |
| ROL-10 | P0 | TC-ROL-17 |
| ROL-11 | P1 | TC-ROL-18 |
| ROL-12 | P1 | TC-ROL-19 |
| ROL-13 | P1 | TC-ROL-20 |
| ROL-14 | P1 | TC-ROL-21 |
| ROL-15 | P1 | TC-ROL-22 |
| ROL-16 | P2 | fără test la hackathon |
