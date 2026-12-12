# TourMind · PRD 00 · Overview

> Se citește primul. Dă contextul comun pentru echipă și pentru Claude Code; celelalte PRD-uri intră în detalii.

| | |
|---|---|
| **Produs** | TourMind: tour manager AI pentru artiști independenți, agenții și label-uri |
| **Context** | HackStage, 12–13 decembrie 2026, București · categoria *Live & Festivals*. Clipurile TikTok / Reels din Tour Memory răspund și provocării *Jackpot* (clipuri UGC automate pentru piesele artiștilor) |
| **Echipa** | T1 (tehnic) · T2 (tehnic) · N1, N2 (non-tehnici) |
| **Versiune** | v1 · 10 decembrie 2026 |
| **Documente** | harta completă în §14 |

## 1. Pe scurt

TourMind ajută artiștii și echipele lor să organizeze un turneu și să învețe din fiecare concert. Agenții AI verifică din timp dacă sala are echipamentul cerut de trupă, țin echipa sincronizată în ziua concertului și recomandă ce să schimbe în orașul următor. Funcția principală, **Tour Memory**, adună clipurile și pozele filmate de fani, le transformă în clipuri personale și în aftermovie-ul serii și măsoară din ele reacția publicului la fiecare piesă. Datele și momentele reale alimentează concertul următor: setlistul, promovarea și pregătirea tehnică.

## 2. Problema

- La fiecare concert, sute de oameni filmează, dar materialele rămân în telefoane. Artistul pierde cel mai autentic conținut pe care îl are.
- Artistul nu știe precis ce piese au mers și ce nu. Setlistul și promovarea se decid din intuiție.
- Nepotrivirile dintre rider-ul trupei și echipamentul sălii se descoperă de multe ori abia la soundcheck.
- În ziua concertului, informația e împrăștiată în PDF-uri, emailuri și mesaje.
- Problemele de vânzare a biletelor se văd târziu, când mai e puțin timp de reacție.

## 3. Utilizatori

| Rol | Cine e | Ce primește de la TourMind |
|---|---|---|
| Fan | spectator la concert, fără cont | clipul lui personal și un poster, din materialele pe care le-a încărcat |
| Fotograf / videograf | angajat sau acreditat la concert | un loc unde își încarcă materialele, folosite cu prioritate în montaj |
| Echipă (crew) | tehnicieni, producție, logistică | programul zilei și un asistent care răspunde din documentele turneului |
| Artist | trupa sau artistul solo | momentele serii, rapoartele, aprobarea materialelor oficiale |
| Tour manager | organizează turneul | tot: săli, rider, program, montaje, rapoarte, recomandări, aprobări |
| Label | casa de discuri sau managementul | rapoartele și materialele, doar pentru vizualizare |

Detalii, permisiuni și consimțământ: [01-roluri-si-acces.md](01-roluri-si-acces.md).

## 4. Funcții, prioritate și responsabili

| Funcție | PRD | Prioritate | Ce face, pe scurt | Responsabil |
|---|---|---|---|---|
| Roluri și acces | [01](01-roluri-si-acces.md) | must have | conturi pe roluri, link-uri pentru fani, consimțământ | T2 |
| Date comune | [02](02-date-comune.md) | must have | schema bazei de date, fișierele de intrare, datele de test | T1 + T2 |
| Tour Memory · ingest | [10](10-tour-memory-ingest.md) | must have | încărcare, sincronizare, analiză, reacția publicului | T1 |
| Tour Memory · montaj | [11](11-tour-memory-montaj.md) | must have | regizorul, montajul și toate clipurile rezultate | T1 |
| Show Report | [20](20-show-report.md) | must have | raportul concertului, a doua zi | T2 |
| Rider Auditor | [21](21-rider-auditor.md) | must have | rider-ul trupei comparat cu echipamentul sălii | T2 |
| Crew Copilot | [22](22-crew-copilot.md) | must have | programul zilei + chat cu răspunsuri din documente (RAG) | T1 (backend), T2 (interfață) |
| Tour Radar | [23](23-tour-radar.md) | must have | harta turneului, vânzări, setlist și promovare pentru orașul următor | T2 |
| Tour Planner | [24](24-tour-planner.md) | **cea mai mică** | săli, orașe, buget și preț pe bilet | T2, doar dacă rămâne timp |

**Ordinea de construcție la hackathon:** 01 + 02 în primele 2 ore, împreună. Apoi, în paralel:

- **T1:** 10 → 11 → 22 (backend-ul RAG);
- **T2:** 20 → 21 → 23 → 22 (interfața) → 24, doar dacă rămâne timp.

T2 nu așteaptă după T1: Show Report și Tour Radar pornesc pe reacțiile demonstrative din seed ([02 §5.6](02-date-comune.md)).

**Ordinea în care tăiem dacă rămânem în urmă** (primul tăiat sus):

1. Tour Planner iese complet; în pitch apare ca pas următor.
2. Tour Radar rămâne harta cu un singur oraș complet (Brașov): ritm, alertă, teaser, setlist.
3. Crew Copilot rămâne doar chat-ul, fără editorul de day sheet.
4. Rider Auditor rămâne lista de riscuri și emailul, fără planul de scenă desenat.
5. Analiza din Tour Memory se reduce la sincronizare și volumul publicului (fără cântat în cor, mișcare și tipul cadrului).
6. Din rezultatele Tour Memory rămân clipul personal, aftermovie-ul și teaserul (fără reels și carusel).

Tour Memory (clipul personal + aftermovie) și Show Report nu se taie: ele sunt povestea demo-ului.

## 5. Bucla produsului

**Tour Planner** (alegi orașele, sălile, bugetul) → **Rider Auditor** (verifici sala față de rider) → **Crew Copilot** (ziua concertului) → **Tour Memory** (fanii încarcă, ies clipuri și reacții) → **Show Report** (ce a mers) → **Tour Radar** (ce facem în orașul următor) → înapoi la Rider Auditor pentru orașul următor și la Tour Planner pentru turneul următor.

| De la | Către | Ce se transmite |
|---|---|---|
| Tour Planner | Rider Auditor, Crew Copilot, Tour Radar | sala aleasă și fișa ei, regulile sălii, costul total al concertului |
| Rider Auditor | Crew Copilot | riscurile tehnice și emailul trimis sălii |
| Crew Copilot | Show Report | problemele notate de echipă (`show_issues`) |
| Tour Memory | Show Report, Tour Radar | reacția pe piese (`reactions`, `reaction_timeline`), clipurile, teaserul |
| Show Report | Tour Radar, label | topul pieselor, momentul serii |
| Tour Radar | concertul următor | setlistul ajustat și postarea de promovare, după aprobare |

Fiecare funcție merge și singură: dacă un pas anterior lipsește, folosește datele introduse manual (de exemplu, costul total al concertului se poate scrie de mână când nu există Tour Planner).

## 6. Principii (nu se negociază)

1. **Footage real.** Materialele fanilor nu trec prin modele de generare video. Pozele primesc doar mișcare din cod (Ken Burns, parallax, ritm pe beat).
2. **AI generativ doar pentru grafică.** Intro, outro, overlay, șablonul de poster se pregătesc o dată pe turneu (N2), ca fișiere statice.
3. **Omul aprobă.** Nimic nu se publică, nu se trimite și nu se schimbă în setlist fără aprobarea explicită a unui om (01 §6).
4. **LLM-ul nu vede video.** Primește JSON compact, răspunde după o schemă validată, iar dacă greșește intră o variantă pe reguli.
5. **Surse, nu invenții.** Răspunsurile din documente au citări; când informația lipsește, agentul spune „nu găsesc”. Textele generate folosesc doar cifrele din datele primite.
6. **Etichete cinstite.** Datele demonstrative sau simulate sunt marcate ca atare în interfață și în pitch.
7. **Consimțământ și confidențialitate.** Fanii își dau acordul la încărcare; datele de localizare din fișiere nu se salvează; oricine își poate șterge materialele (01 §5).
8. **Demo-ul supraviețuiește fără rețea.** Rezultatele cheie sunt pre-generate, iar răspunsurile LLM pentru scenariul demo sunt salvate și pot fi redate (§11).

## 7. Arhitectura

Totul rulează local, într-un `docker-compose`. Diagrama completă e pe [Whiteboard-ul TourMind](https://claude.ai/artifact/UuQSWbfX5d1qcmLUaKbMQD).

| Componentă | Tehnologie | Rol |
|---|---|---|
| Frontend | Next.js (TypeScript) | pagina fanului din QR, dashboard, ecranele agenților, Remotion Player pentru preview |
| API | FastAPI (Python) | autentificare, URL-uri presemnate, job-uri, endpoint-urile agenților, SSE pentru progres |
| Bază de date | Postgres + pgvector | toate datele; pgvector pentru indexul RAG al Crew Copilot |
| Fișiere | MinIO (compatibil S3), compilat din sursă (§12) | clipuri, poze, PDF-uri, randări, asset-uri |
| Worker Python | Python + LangGraph | pașii Tour Memory și agenții; preia job-uri din tabelul `jobs` |
| Worker video | Node + Remotion | compoziția finală a clipurilor și a pozelor |
| LLM | prin API (modelul se alege la ora 0) | regizor, structurare rider, rezumate, RAG, recomandări; output structurat (JSON Schema) |
| Embeddings | model multilingv (română), local sau prin API | RAG; ales la ora 0 |

**Fără Redis și fără n8n la demo.** Coada de job-uri e tabelul `jobs` din Postgres (worker-ul ia job-uri cu `SELECT … FOR UPDATE SKIP LOCKED`), progresul ajunge în interfață prin SSE sau polling, iar cache-ul analizelor e idempotența pe `sha256`. Redis, n8n și căutarea semantică în clipuri sunt pentru producție.

## 8. Ce intră în demo și ce rămâne pentru viitor

| Funcționalitate | PRD | Demo | Viitor |
|---|---|---|---|
| Încărcare prin QR, consimțământ, ștergerea datelor | 01, 10 | ✓ | |
| Upload pentru fotografi și videografi | 10 | ✓ | |
| Sincronizare audio, plasarea pozelor, analiză, reacții | 10 | ✓ | |
| Clip personal + poster | 11 | ✓ | |
| Aftermovie, teaser pentru orașul următor | 11 | ✓ | |
| Reels pe refrene, carusel | 11 | ✓ (P1) | |
| Show Report cu curba de energie | 20 | ✓ | |
| Rider Auditor cu plan de scenă și email (copiere + `mailto:`) | 21 | ✓ | OCR pentru ridere scanate |
| Crew Copilot: day sheet + chat RAG + regulile sălii | 22 | ✓ | |
| Tour Radar: hartă, ritm, break-even, setlist, postare | 23 | ✓ | |
| Tour Radar: harta zonelor (procent vândut pe zone) | 23 | ✓ (P1) | colorare pe locuri |
| Tour Planner: săli, buget și preț pe bilet | 24 | dacă rămâne timp | |
| Tour Planner: carduri de oraș și proximitate | 24 | dacă rămâne timp | |
| Tour Planner: echipa turneului, cazarea estimată | 24 | dacă rămâne timp | rezervări prin Booking / Airbnb |
| Login cu roluri | 01 | ✓ (simplu) | SSO, organizații |
| Cameră în aplicație cu filtre | 10 | | ✓ |
| Microfon fix lângă pupitrul de sunet (reacție independentă de public) | 10 | | ✓ |
| Înregistrarea de la mixer ca referință de sincronizare | 10, 11 | | ✓ |
| Redis, n8n, căutare semantică în clipuri | §7 de mai sus | | ✓ |
| Booking direct, review-uri de la artiști, disponibilitatea sălilor | 24 | | ✓ |
| Local Scout (artiști locali pentru colaborări) | 24 | | ✓ |
| Layout de turneu din date de streaming | 24 | | ✓ |
| Postare automată pe rețele sociale, campanii plătite | 23 | | ✓ |
| Integrare live cu platforme de ticketing | 23 | | ✓ |

**În afara produsului, chiar și în viitor:** generare video peste materialele fanilor, recunoaștere facială, profilarea individuală a fanilor.

## 9. Datele din demo

Demo-ul folosește două seturi de date, marcate clar în interfață:

1. **Concertul live** (date reale): footage filmat din 4–6 unghiuri, de la aceeași interpretare, folosit **cu acordul** trupei și al celor filmați; piesa de referință cu drepturi clarificate. Trece prin pipeline-ul real: sincronizare, analiză, montaj. Pe el se demonstrează clipul personal și aftermovie-ul.
2. **Turneul „Ecou” al lui Artist X** (date demonstrative, din [studiul de caz](https://claude.ai/artifact/K2dYALtpe1kMbZ3YNiuFhA)): 4 orașe, săli fictive, reacții sintetice pentru Cluj, vânzări simulate. Pe el se demonstrează povestea completă: Show Report, Tour Radar, Rider Auditor, Crew Copilot. Interfața afișează eticheta „date demonstrative”.

Concertul live intră în același turneu ca un al cincilea concert (de exemplu „Concert demo · HackStage”), ca bucla să se vadă și pe date reale. Concertele demonstrative au reacții și cifre, dar nu au clipuri: tot ce arată clipuri reale (momentele din Show Report, teaserul din Tour Radar) folosește concertul live.

**Regula pentru footage:** în demo intră doar materiale pe care avem dreptul să le folosim (footage oferit de organizatori sau de un artist partener cu acord scris, ori filmat de noi cu acordul celor filmați). Clipuri luate de pe Instagram sau YouTube fără acord nu intră. Formatele și structura datelor de test sunt în [02 §6](02-date-comune.md#6-date-de-test).

## 10. Scenariul demo-ului (3 minute, de ajustat după formatul anunțat)

| Timp | Ce se arată | Cine | Plasă de siguranță |
|---|---|---|---|
| 0:00 | Problema, într-o frază: fanii filmează tot, materialele se pierd, turneele se planifică pe intuiție | N1 | – |
| 0:15 | **Tour Memory, momentul 1:** pe ecran apare QR-ul; un membru al juriului sau N2 încarcă 2–3 clipuri de la concertul live și apasă „Gata” | N2 / juriul | clipuri pregătite pe telefonul lui N2 |
| 0:40 | **Momentul 2:** aftermovie-ul concertului live (pre-generat), 20 de secunde | N1 | video de rezervă |
| 1:05 | **Show Report** pentru Cluj (date demonstrative): curba de energie, momentul serii, blocul lent, rezumatul. Apoi raportul concertului live: click pe vârf → clipurile fanilor din acel moment | N1 | screenshot |
| 1:35 | **Tour Radar:** Brașov e roșu și sub pragul de break-even; teaserul din clipurile concertului live + setlistul ajustat după reacțiile de la Cluj; „Aprobă” | N1 | screenshot |
| 2:05 | **Rider Auditor:** rider-ul pentru sala din Brașov, planul de scenă cu roșu, emailul gata de copiat | N1 | rezultat pre-generat |
| 2:25 | **Crew Copilot:** o întrebare de la juriu, răspuns cu sursa citată | juriul | întrebare pregătită |
| 2:45 | Revenim la telefonul de la 0:15: **clipul personal e gata** | N2 | clip pre-generat |
| 2:55 | Închidere: „Fiecare concert îl face pe următorul mai bun” | N1 | – |

T1 sau T2 stă la laptop pe toată durata. Video-ul de rezervă al întregului demo se înregistrează după ora 18 (plan de lucru).

## 11. Cerințe transversale

| Zonă | Cerință |
|---|---|
| Performanță | clipul personal gata în cel mult 5 minute de la „Gata”, pentru 3 clipuri de cel mult 60 s fiecare, pe laptopul de demo (se măsoară la ora 0–2 și se ajustează). Răspunsul Crew Copilot în cel mult 8 s. Paginile se încarcă în cel mult 2 s pe rețeaua locală |
| Fiabilitate la demo | **mod demo** (variabilă de mediu `DEMO_MODE=1`): rezultatele cheie (aftermovie, teaser, raport, propuneri) sunt pre-generate; răspunsurile LLM pentru întrebările din scenariu se salvează la prima rulare și se redau dacă API-ul nu răspunde în 10 s. Harta din Tour Radar nu depinde de internet. Data curentă se poate fixa cu `TODAY_OVERRIDE` (de exemplu `2027-02-28`), ca vânzările și propunerile din Tour Radar să corespundă studiului de caz |
| Securitate | URL-uri presemnate valabile 15 minute; tipul fișierelor verificat după conținut, nu după extensie; token-urile fanilor sunt aleatoare (32 de octeți) și se salvează doar ca hash; secretele stau în `.env`, care nu intră în git |
| Confidențialitate | datele GPS din EXIF nu se citesc în baza de date și nu ajung în randări; materialele fanilor sunt private până la aprobare; ștergerea la cerere șterge și fișierele din MinIO (01 §5) |
| Limbă | interfața în română; codul, numele de tabele și câmpurile în engleză |
| Dispozitive | pagina fanului e gândită pentru telefon (iOS Safari și Chrome pe Android, inclusiv fișiere HEVC/HEIC); dashboard-ul pentru laptop |
| Accesibilitate | contrast suficient, butoane mari pe telefon, subtitrări în clipuri unde există text |
| Observabilitate | fiecare job are status, durată și motivul erorii, vizibile tour managerului; log-uri structurate în worker |

## 12. Riscuri principale

| Risc | Impact | Răspuns |
|---|---|---|
| Fanii încarcă puțin | reacția nu se poate măsura sigur | banda de încredere și „date insuficiente” (20); motivare: clipul personal se primește doar după încărcare; viitor: microfon fix |
| Modelele grele (allin1, Demucs) merg greu pe laptop | timpi mari de procesare | analiza pieselor se face o dată, la crearea setlistului; secțiunile se pot adnota manual; Demucs e opțional (10 §18) |
| Versiunea live diferă de piesa de studio | sincronizarea eșuează | ancoră pe cel mai bun clip și sincronizare între clipuri; viitor: înregistrarea de la mixer (10 §8.2) |
| Rețea instabilă la eveniment | LLM-ul sau harta nu răspund | mod demo cu răspunsuri salvate; hartă SVG offline |
| T2 e supraîncărcat | agenții nu se termină | ordinea de tăiere din §4; T1 preia Crew Copilot după Tour Memory |
| Drepturi asupra footage-ului și muzicii | risc juridic și de imagine | doar materiale cu acord (§9); muzică cu drepturi clarificate |
| MinIO nu mai are imagini sau binare oficiale (Docker Hub, quay.io, `dl.min.io`), iar repo-ul upstream e arhivat | fără patch-uri de securitate; prima construire durează câteva minute | la demo: compilat din sursă, fixat pe `RELEASE.2025-10-15T17-29-55Z` (`infra/minio/`), totul pe rețeaua locală; în producție: se reevaluează un alt server compatibil S3 (codul vorbește doar S3, deci schimbarea nu atinge aplicația) |

## 13. Model de business (pentru pitch, estimativ)

| Plan | Pentru cine | Preț orientativ |
|---|---|---|
| Artist | artiști independenți | ~25 EUR / lună |
| Agency / Label | mai mulți artiști, dashboard comun | ~140 EUR / lună |
| Festival | per eveniment: aftermovie, clipuri pentru fani, vizibilitate pentru sponsori pe fiecare clip distribuit | per eveniment |

Prețurile sunt ipoteze de lucru pentru pitch, nu rezultate ale unei cercetări de piață.

## 14. Harta documentelor și convenții

| Document | Conținut |
|---|---|
| [00-overview.md](00-overview.md) | acest document |
| [01-roluri-si-acces.md](01-roluri-si-acces.md) | roluri, autentificare, permisiuni, consimțământ, aprobări |
| [02-date-comune.md](02-date-comune.md) | schema de referință, stocarea fișierelor, formatele de intrare, datele de test |
| [10-tour-memory-ingest.md](10-tour-memory-ingest.md) | de la încărcare la reacția pe piese |
| [11-tour-memory-montaj.md](11-tour-memory-montaj.md) | de la materiale analizate la clipuri |
| [20-show-report.md](20-show-report.md) | raportul de a doua zi |
| [21-rider-auditor.md](21-rider-auditor.md) | rider-ul față de sală |
| [22-crew-copilot.md](22-crew-copilot.md) | day sheet și RAG |
| [23-tour-radar.md](23-tour-radar.md) | turneul ca întreg, orașul următor |
| [24-tour-planner.md](24-tour-planner.md) | planificarea turneului |
| [teste/T00-strategie.md](../teste/T00-strategie.md) | cum testăm; câte un document de teste pentru fiecare PRD (`T01` … `T24`) |
| [date-de-test/D00-index.md](../date-de-test/D00-index.md) | conținutul exact al fiecărui fișier din `testdata/` (`D01` … `D05`) |

**Convenții**

- Fiecare cerință are un ID (`TMI-03`, `RID-07` …) folosit în issue-uri și în commit-uri.
- Prioritate: **P0** = fără el funcția nu există la demo · **P1** = intră dacă e timp, înainte de ora 20 · **P2** = doar în pitch sau după hackathon.
- **Sursa de adevăr pentru formate** e folderul `contracts/` din repo. Până la ora 2 se creează din [02](02-date-comune.md); după aceea, orice schimbare de schemă se face întâi în `contracts/`, apoi în cod și, la final, în PRD.
- Timpul: momentele absolute se salvează în UTC; poziția în concert se exprimă în `concert_t` (secunde de la urcarea pe scenă). Fusul orar implicit: `Europe/Bucharest`.
- Banii: RON, cu două zecimale.
- Exemplele cu valori (Ana, m17, Hala Someș) sunt ilustrative și vin din studiul de caz.

**Pentru Claude Code**

1. Pentru orice issue, citește acest document, PRD-ul indicat în issue și fișierele din `contracts/` la care trimite.
2. Nu inventa câmpuri, tabele sau endpoint-uri care nu există în `contracts/`. Dacă lipsește ceva, propune schimbarea în `contracts/` în același PR și spune asta în descriere.
3. Respectă principiile din §6, mai ales 1, 3 și 4.
4. Un issue e gata când trec testele din `teste/` legate de cerințele lui (ID-urile `TC-…`), pe datele din `testdata/` descrise în `date-de-test/`.

## 15. Glosar

| Termen | Sens |
|---|---|
| `concert_t` | poziția în concert, în secunde, de la momentul în care trupa urcă pe scenă (0) |
| Ofset | poziția la care începe un clip, pe axa concertului sau în piesă |
| Sincronizare | găsirea ofsetului unui clip prin compararea sunetului cu o referință |
| Fereastră | bucată scurtă de timp analizată: 2 s în clipuri (`media_windows`), 10 s pe axa concertului (`reaction_timeline`) |
| Reacție | scor între 0 și 1 al intensității publicului, relativ la restul serii (10 §10) |
| Bandă de încredere | cât de sigur e scorul de reacție, în funcție de câte surse îl susțin |
| Beat / downbeat | bătaia ritmică / prima bătaie dintr-o măsură; tăieturile cad pe downbeat |
| Secțiune | parte a piesei: intro, strofă, refren, bridge, outro |
| EDL | *edit decision list*: lista de cadre a unui montaj, în JSON |
| Regizor | pasul care alege cadrele (LLM + variantă pe reguli) |
| Rider tehnic | documentul trupei cu tot ce îi trebuie pe scenă |
| Input list | tabelul din rider cu canalele de sunet (sursă, microfon, DI) |
| Fișa sălii | lista echipamentelor și a dotărilor sălii |
| Day sheet | programul zilei de concert pentru echipă |
| RAG | răspunsuri generate doar din fragmentele de documente găsite pentru întrebare |
| Ritmul vânzărilor | biletele vândute până acum față de câte ar fi trebuit vândute la acest moment |
| Break-even | numărul de bilete (sau prețul) la care încasările acoperă costurile |
| Teaser | clip scurt cu cele mai bune momente ale serii, pentru promovarea orașului următor |

## 16. Legături

- Whiteboard (arhitectura): https://claude.ai/artifact/UuQSWbfX5d1qcmLUaKbMQD
- Studiul de caz (exemplu cap-coadă): https://claude.ai/artifact/K2dYALtpe1kMbZ3YNiuFhA
- Planul de lucru pentru HackStage: https://claude.ai/artifact/QRBzEWZK7DzFoZAJPQ2geD
