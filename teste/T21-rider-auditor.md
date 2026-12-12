# TourMind · Teste · T21 · Rider Auditor

| | |
|---|---|
| **PRD** | [21 · Rider Auditor](../prd/21-rider-auditor.md) |
| **Responsabil** | T2 |
| **Date** | rider-ul și rezultatele așteptate ([D02](../date-de-test/D02-rider-si-documente.md)), sălile ([D01 §2](../date-de-test/D01-turneu-sali-bilete.md)) |

## 1. Extragerea

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-RID-01 | RID-01 | I | P0 | `POST /api/tours/{ecou}/riders` cu `rider_artistx_2027.pdf` | se creează documentul și rider-ul; jobul `rider_extract`; pdfplumber găsește tabelul input list pe pagina 3 și tabelul de backline pe pagina 6, cu pagina păstrată pe fiecare rând |
| TC-RID-02 | RID-02 | I | P0 | Structurarea cu `FakeLLM` (răspuns înregistrat), apoi unirea | rezultatul validează cu `rider_requirements.schema.json`; după unire, cerințele sunt exact cele din `expected/rider_items.json`, după regula de potrivire din [D02 §2](../date-de-test/D02-rider-si-documente.md) |
| TC-RID-03 | RID-02 | L | P0 | Structurarea cu modelul real, de 3 ori | toate cele 3 rulări dau, după unire, cele 24 de cerințe din `expected/rider_items.json` |
| TC-RID-04 | RID-03 | U | P0 | Verificarea canalelor pe: cerințele corecte; aceleași fără canalul 7; cu canalul 12 de două ori | mesajul „Am extras canalele 1–16 din tabelul de pe pagina 3”; avertisment care numește canalul 7; avertisment care numește canalul 12 |
| TC-RID-05 | RID-03 | I | P0 | `rider_scanat.pdf` | eroarea `scanned_pdf` și mesajul din [21 §5.1](../prd/21-rider-auditor.md); nicio cerință salvată |
| TC-RID-06 | RID-04 | U | P0 | Normalizarea: „Shure SM-58”, „Active DI”, „floor monitor”, „DI activă”, „Drum riser”; unirea a 5 DI-uri din tabel cu DI-ul de rezervă | `shuresm58`, `diactiv`, `wedge`, `diactiv`, `praticabil`; o singură cerință `diactiv` cu cantitatea 6 și canalele `8-10, 15-16` |

## 2. Comparația

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-RID-07 | RID-05 | I | P0 | `POST /api/concerts/{ecou-cluj}/rider-audits` | 20 verzi, 2 galbene, 2 roșii; verificările care nu sunt verzi și motivele lor sunt cele din `expected/rider_hala-somes.json`; `venue_value` e „2” la circuitele de 32 A și „4” la monitoare |
| TC-RID-08 | RID-05 | I | P0 | Verificarea pentru Iași, Brașov și Timișoara | Sala Copou 22/1/1, Arena Tâmpa 22/1/1, Clubul Bega 21/1/2, cu cerințele și motivele din fișierele `expected/rider_{venue_ref}.json` |
| TC-RID-09 | RID-05 | U | P0 | Ordinea regulilor: o cerință `brought_by_band` pe care sala nu o are; o potrivire propusă de LLM pentru un nume necunoscut | prima e verde, cu nota „adus de trupă”; a doua e cel mult galbenă |
| TC-RID-10 | RID-05 | U | P0 | O cerință `hospitality` și una `other` în lista rider-ului | apar în lista rider-ului, dar nu au rând în `rider_checks` și nu intră în totaluri |
| TC-RID-11 | RID-06 | E | P0 | Pagina verificării pentru Cluj | verificările grupate, roșu sus; rezumatul „2 probleme grave, 2 de confirmat, 20 în regulă” |

## 3. Planul de scenă și emailul

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-RID-12 | RID-08 | I | P0 | `rider_audits.stage_plot` pentru cele 4 săli | validează cu `stage_plot.schema.json`; elementele roșii și galbene sunt cele din [D02 §4](../date-de-test/D02-rider-si-documente.md) (la Cluj: `mon5` și `power-sl` roșii) |
| TC-RID-13 | RID-08 | E | P0 | Planul de scenă pentru Cluj, click pe `mon5` | elementele au culorile din TC-RID-12; click-ul arată verificarea monitoarelor (5 cerute, 4 în sală) |
| TC-RID-14 | RID-07 | U | P0 | Emailul pentru Cluj, cu `FakeLLM` (răspuns bun), apoi cu un răspuns din care lipsește DI-ul | primul: conține toate cele 4 elemente roșii și galbene, subiectul „Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice”, termenul 20.02.2027 (concertul minus 7 zile), limba română; al doilea: se folosește șablonul, care le conține pe toate |
| TC-RID-15 | RID-07 | E | P0 | „Copiază” și „Deschide în email” pe emailul pentru Cluj; apoi un email de peste 1.800 de caractere | clipboard-ul are textul; link-ul `mailto:` are destinatarul `productie@exemplu.ro`, subiectul și textul; `rider_emails.status` devine `copied`, respectiv `opened_mailto`; la textul lung rămâne doar „Copiază”, cu mesajul din [21 §5.4](../prd/21-rider-auditor.md) |
| TC-RID-16 | RID-01, RID-05, RID-07 | P | P0 | Verificarea completă pentru Cluj (extragere, comparație, email), pe laptopul de demo | cel mult 60 s |
| TC-RID-17 | RID-06 | A | P0 | `crew@` și `artist@` cer `GET /api/rider-audits/{id}` și `PATCH /api/rider-emails/{id}`; `label@` cere `GET` | echipa și artistul: 200 la citire, 403 la modificare; label-ul: 403 |

## 4. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-RID-18 | RID-09 | I | P1 | Rider cu „Sennheiser e935” la voce, sala cu Shure SM58 | LLM-ul propune potrivirea, cu justificare; rezultatul e galben |
| TC-RID-19 | RID-10 | A | P1 | `PATCH /api/rider-items/{wedge}` la cantitatea 4, apoi o nouă verificare pentru Cluj | monitoarele devin verzi; restul rezultatelor rămân la fel |
| TC-RID-20 | RID-11 | A | P1 | `PATCH /api/rider-checks/{circuitele 32 A}` cu `{resolved: true, note}` | `resolved_at` și `resolved_note` completate; în Show Report, verificarea nu mai apare ca nerezolvată |
| TC-RID-21 | RID-12 | I | P1 | Se adaugă un monitor în fișa Hala Someș | se pornește automat o verificare nouă, în care monitoarele sunt verzi |
| TC-RID-22 | RID-13 | I | P1 | Un rider cu cerințe de consolă și de lumini, față de o fișă care le menționează | cerințele `foh` și `lighting` primesc verificare (nu mai sunt doar listate) |

<!-- acoperire -->
## 5. Acoperire

Cerințe P0 și P1: 13, toate acoperite de cel puțin un test. Cerințe P2: 2, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| RID-01 | P0 | TC-RID-01, TC-RID-16 |
| RID-02 | P0 | TC-RID-02, TC-RID-03 |
| RID-03 | P0 | TC-RID-04, TC-RID-05 |
| RID-04 | P0 | TC-RID-06 |
| RID-05 | P0 | TC-RID-07, TC-RID-08, TC-RID-09, TC-RID-10, TC-RID-16 |
| RID-06 | P0 | TC-RID-11, TC-RID-17 |
| RID-07 | P0 | TC-RID-14, TC-RID-15, TC-RID-16 |
| RID-08 | P0 | TC-RID-12, TC-RID-13 |
| RID-09 | P1 | TC-RID-18 |
| RID-10 | P1 | TC-RID-19 |
| RID-11 | P1 | TC-RID-20 |
| RID-12 | P1 | TC-RID-21 |
| RID-13 | P1 | TC-RID-22 |
| RID-14 | P2 | fără test la hackathon |
| RID-15 | P2 | fără test la hackathon |
