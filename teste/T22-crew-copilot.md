# TourMind · Teste · T22 · Crew Copilot

| | |
|---|---|
| **PRD** | [22 · Crew Copilot](../prd/22-crew-copilot.md) |
| **Responsabili** | T1 (căutarea și răspunsul) · T2 (interfața) |
| **Date** | programul zilei și setul de evaluare ([D03](../date-de-test/D03-crew-copilot.md)), documentele ([D02](../date-de-test/D02-rider-si-documente.md)), regulile sălilor ([D01 §2.2](../date-de-test/D01-turneu-sali-bilete.md)) |

## 1. Programul zilei

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-CC-01 | CC-01 | E | P0 | Tour managerul deschide programul de la Cluj, schimbă ora catering-ului și salvează; echipa deschide pagina la 16:45 (ceas simulat) | modificarea se vede; „Soundcheck Artist X” e evidențiat ca punctul curent; hotelul și contactele au apel prin atingere |
| TC-CC-02 | CC-02 | A | P0 | `POST /api/concerts/{ecou-cluj}/daysheet/share-token`; `GET /api/public/daysheet/{token}` fără cookie; regenerare; din nou cu tokenul vechi | link-ul merge fără login, fără chat și fără contactul `managers` (Andrei R.); după regenerare, tokenul vechi dă 404 |
| TC-CC-03 | CC-03 | A | P0 | `crew@` raportează „Monitorul 3 a pocnit” cu severitatea `minor` | rând nou în `show_issues`, cu ora; apare în Show Report-ul concertului |
| TC-CC-04 | CC-01 | A | P0 | `crew@` cere `PUT /api/concerts/{ecou-cluj}/daysheet`; `label@` cere `POST /api/copilot/ask` | 403 la amândouă |

## 2. Indexarea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-CC-05 | CC-04 | I | P0 | Indexarea rider-ului | fragmente de aproximativ 500 de caractere, cu suprapunere de 100; rândul 12 al input list-ului e întreg într-un singur fragment: „Ch 12 · Lead vocal · Shure KSM9 · short boom”; fiecare fragment are pagina; embedding-urile au dimensiunea `D` aleasă |
| TC-CC-06 | CC-04, CC-09 | I | P0 | Indexarea documentelor din seed | există fragmente pentru: rider, cele 4 fișe, regulile celor 4 săli (`venue_rules`), răspunsul Hala Someș, programele celor 4 zile și contractul (`managers`) |
| TC-CC-07 | CC-08 | I | P0 | Soundcheck-ul de la Cluj mutat la 17:00 și salvat; apoi Q01 | în cel mult 30 s, răspunsul spune 17:00 și citează versiunea nouă; versiunea veche are `superseded_by` și nu mai apare în căutare |

## 3. Căutarea, răspunsul și citările

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-CC-08 | CC-05 | I | P0 | Q14 (onorariul) ca `crew@`, apoi ca `tm@`; se înregistrează fragmentele găsite | pentru echipă, niciun fragment din contract nu apare printre fragmentele găsite (filtrul e în SQL); pentru tour manager, apare |
| TC-CC-09 | CC-05 | I | P0 | Q01 pe concertul `ecou-cluj` și Q10 („Unde se poate vinde merch la Brașov?”) | Q01 caută doar în documentele Clujului și ale turneului; Q10 trece pe documentele Brașovului și citează regulile Arenei Tâmpa |
| TC-CC-10 | CC-06 | U | P0 | `FakeLLM` citează un fragment care nu a fost găsit; apoi un citat care nu e în fragment; apoi un răspuns fără nicio citare validă | citările greșite se elimină; răspunsul fără citare validă devine „nu găsesc” |
| TC-CC-11 | CC-06 | U | P0 | Căutarea (simulată) întoarce similaritatea maximă 0,2, sub prag, și nicio potrivire de cuvinte, pe concertul `ecou-cluj` | răspunsul „nu găsesc” vine fără apel la LLM (`FakeLLM` nu e chemat), cu contactul de producție al Hala Someș și citarea fragmentului din fișă |
| TC-CC-12 | CC-06 | I | P0 | Q13 („Unde parcăm autocarul?”) | `not_found = true`; sugestia de contact Mihai P., cu citare din fișa Hala Someș |
| TC-CC-13 | CC-06, CC-09 | L | P0 | Setul de evaluare complet ([D03 §2](../date-de-test/D03-crew-copilot.md)), modelul real, de 3 ori | la fiecare rulare: cel puțin 10 din cele 12 întrebări cu răspuns sunt corecte, cu toate documentele așteptate citate; Q13–Q15 primesc „nu găsesc”; Q11 primește răspuns în engleză |
| TC-CC-14 | CC-06 | I | P0 | Toate răspunsurile din TC-CC-13 | niciun răspuns cu `not_found = false` nu e fără citare validă |
| TC-CC-15 | CC-07 | E | P0 | Click pe citarea „Rider, pag. 3” din răspunsul la Q02; apoi pe citarea răspunsului sălii | primul: fragmentul cu fraza evidențiată și „Deschide documentul”, care deschide PDF-ul la `#page=3`; al doilea: textul complet al răspunsului |
| TC-CC-16 | CC-06 | P | P0 | Timpul de răspuns pe setul de evaluare, pe laptopul de demo | cel mult 8 s la fiecare întrebare |

## 4. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-CC-17 | CC-10 | I | P1 | Rezumatul verificării Rider Auditor pentru Cluj, indexat; întrebarea „Ce probleme tehnice avem la Cluj?” | răspunsul pomenește circuitele de 32 A și monitoarele, cu citare din rezumat |
| TC-CC-18 | CC-11 | I | P1 | „KSM9” ca întrebare de un singur cuvânt, cu și fără căutarea hibridă | cu căutarea hibridă, fragmentul cu rândul 12 e printre primele 6 |
| TC-CC-19 | CC-12 | E | P1 | Click pe citarea din rider | PDF-ul se deschide la pagina 3, cu fraza evidențiată în pagină |
| TC-CC-20 | CC-13 | E | P1 | Programul de la Iași pornit din cel de la Cluj | rândurile sunt copiate și pot fi editate înainte de salvare |

<!-- acoperire -->
## 5. Acoperire

Cerințe P0 și P1: 13, toate acoperite de cel puțin un test. Cerințe P2: 2, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| CC-01 | P0 | TC-CC-01, TC-CC-04 |
| CC-02 | P0 | TC-CC-02 |
| CC-03 | P0 | TC-CC-03 |
| CC-04 | P0 | TC-CC-05, TC-CC-06 |
| CC-05 | P0 | TC-CC-08, TC-CC-09 |
| CC-06 | P0 | TC-CC-10, TC-CC-11, TC-CC-12, TC-CC-13, TC-CC-14, TC-CC-16 |
| CC-07 | P0 | TC-CC-15 |
| CC-08 | P0 | TC-CC-07 |
| CC-09 | P0 | TC-CC-06, TC-CC-13 |
| CC-10 | P1 | TC-CC-17 |
| CC-11 | P1 | TC-CC-18 |
| CC-12 | P1 | TC-CC-19 |
| CC-13 | P1 | TC-CC-20 |
| CC-14 | P2 | fără test la hackathon |
| CC-15 | P2 | fără test la hackathon |
