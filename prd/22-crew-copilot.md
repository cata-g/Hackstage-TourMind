# TourMind · PRD 22 · Crew Copilot

Programul zilei și un asistent care răspunde din documentele turneului, cu sursa fiecărui răspuns.

| | |
|---|---|
| **Responsabil** | T1 (backend RAG, după Tour Memory) · T2 (interfață) |
| **Prioritate** | must have; e agentul cu RAG |
| **Depinde de** | [01](01-roluri-si-acces.md) (roluri, vizibilitatea documentelor, link de partajare) · [02](02-date-comune.md) (`documents`, `doc_chunks`, `day_sheets`, `copilot_messages`, `show_issues`) · [21](21-rider-auditor.md) (rider-ul și riscurile) |
| **Folosit de** | [20](20-show-report.md) (`show_issues`) |
| **Teste** | [T22](../teste/T22-crew-copilot.md) |

## 1. Scop

În ziua concertului, echipa are o singură pagină: programul zilei (day sheet) și un chat care răspunde la întrebări despre concert căutând **doar** în documentele turneului: rider, fișa sălii, regulile sălii, răspunsurile sălii la emailuri, programul, riscurile semnalate de Rider Auditor. Fiecare răspuns arată sursa exactă. Când informația nu există, asistentul spune „nu găsesc”, în loc să inventeze. Totul e în aplicația web, nu pe Telegram sau WhatsApp.

## 2. Utilizatori

- **Echipa** (crew): citește programul, întreabă, raportează probleme.
- **Artistul:** la fel ca echipa.
- **Tour managerul:** editează programul, încarcă documente, vede și documentele restricționate.
- **Oricine are link-ul de partajare** (șoferi, personalul sălii): vede doar programul, fără chat.

## 3. Ce intră și ce iese

| Intră | Iese |
|---|---|
| rider-ul, fișele sălilor (PDF), regulile sălilor (`venues.rules_text`), răspunsurile sălilor la emailuri, programul zilei, rezumatul verificării Rider Auditor, contracte (doar `managers`) | `doc_chunks` cu embedding-uri |
| întrebarea și rolul celui care întreabă | răspunsul cu citări (`copilot_messages`) |
| problemele raportate | `show_issues` |

## 4. Programul zilei (day sheet)

**Conținut** (`day_sheets`):

- `items`: ora + ce se întâmplă (+ notă opțională), de exemplu plecarea, încărcarea, soundcheck-ul, catering-ul, deschiderea porților, trupa de deschidere, urcarea pe scenă, ora-limită a sălii, descărcarea;
- `hotel`: nume, adresă, ora de check-in, telefon;
- `contacts`: nume, rol, telefon, vizibilitate (`team` / `managers`);
- adresa sălii și notele de acces din fișa și regulile sălii (afișate automat).

**Reguli:**

- Tour managerul îl editează într-un formular cu rânduri (P0). Copierea programului de la concertul anterior, ca punct de plecare, e P1. Ora de încărcare propusă automat din `venues.prep_hours` (ora urcării pe scenă minus orele de pregătire) e P2.
- La salvare: se generează versiunea text, se salvează ca document `day_sheet` (versiunea veche primește `superseded_by`) și se reindexează. Răspunsurile din chat reflectă modificarea în cel mult 30 s.
- **Link-ul de partajare** `/d/{share_token}`: doar citire, gândit pentru telefon, fără cont; arată doar contactele cu vizibilitate `team`. Tokenul se poate regenera (cel vechi nu mai funcționează).
- **„Raportează o problemă”** pe pagina programului (echipă, artist, tour manager, cu cont): text + severitate (`info` / `minor` / `major`) → `show_issues`, cu ora.

## 5. Indexarea documentelor (job `index_document`)

1. **Surse:** rider (`rider`), fișele sălilor (`venue_sheet`), regulile sălilor (`venue_rules`, generat din `venues.rules_text`), răspunsurile sălilor la emailurile din Rider Auditor, încărcate de tour manager ca text sau PDF (`other`), programul (`day_sheet`), rezumatul verificării Rider Auditor (`other`, P1), contracte (`contract`, vizibilitate `managers`).
2. **Extragerea:** PDF-urile cu pdfplumber, pe pagini; documentele text (programul, regulile, răspunsurile primite ca text) se citesc direct, fără pagină. Rândurile de tabel devin rânduri de text („Ch 12 · Lead vocal · Shure KSM9 · short boom”, din input list-ul rider-ului, scris în engleză); paragrafele rămân paragrafe; fiecare bucată își păstrează pagina și cel mai apropiat titlu.
3. **Fragmentarea:** aproximativ 500 de caractere, cu suprapunere de 100; un rând de tabel nu se rupe niciodată în două fragmente.
4. **Embedding-uri:** modelul multilingv ales la ora 0 (de exemplu un model din familia multilingual-e5, local, sau unul prin API), în loturi.
5. **Versiuni:** un document nou care înlocuiește unul vechi primește `superseded_by` pe cel vechi; fragmentele versiunilor vechi nu mai intră în căutare.

## 6. Căutarea și răspunsul

1. **Ce documente pot intra:** ale turneului curent, cu vizibilitatea permisă rolului ([01 §4](01-roluri-si-acces.md)), neînlocuite de o versiune nouă. Dintre documentele legate de un concert sau de o sală, intră doar cele ale concertului deschis și ale sălii lui; dacă întrebarea pomenește alt oraș sau altă sală din turneu, se caută în documentele acelui concert. Filtrele se aplică **în interogarea SQL**, nu după.
2. **Căutarea:** primele 8 fragmente după similaritatea vectorială (pgvector, cosinus). P1: căutare hibridă, plus primele 8 după potrivirea de cuvinte (full-text Postgres, cu `unaccent`), combinate și reordonate. Se păstrează primele 6.
3. **Fără rezultate relevante:** dacă cea mai bună similaritate e sub prag (calibrat pe setul de evaluare; punct de pornire 0,35) și nu există potriviri de cuvinte, răspunsul e direct „nu găsesc”, fără apel la LLM, completat de cod cu contactul de producție al sălii concertului (din `venues`) și citarea fragmentului din fișa sălii care îl conține, dacă există.
4. **Răspunsul (LLM):** în limba întrebării (de obicei română), cel mult 3 propoziții, **doar din fragmentele primite**, cu citare pentru fiecare afirmație. Dacă fragmentele nu conțin răspunsul: `not_found = true` și, dacă un fragment conține un contact potrivit, sugestia de contact, tot cu citare. Schema: `contracts/json/copilot_answer.schema.json`.

```json
{ "answer": "Rider-ul cere Shure KSM9 pe canalul 12. Sala a confirmat pe email că are doar Beta 58A, iar solistul a acceptat înlocuirea.",
  "citations": [ { "chunk_id": "…", "document": "Rider Artist X", "page": 3, "quote": "Ch 12 · Lead vocal · Shure KSM9" },
                 { "chunk_id": "…", "document": "Răspuns Hala Someș", "page": null, "quote": "Avem doar Beta 58A pentru voce; solistul a confirmat că e în regulă." } ],
  "not_found": false,
  "suggested_contact": null }
```

5. **Validarea:** fiecare `chunk_id` citat trebuie să fie printre fragmentele găsite, iar `quote` trebuie să existe în textul fragmentului (după normalizarea spațiilor și a diacriticelor). Citările care nu trec sunt eliminate. **Un răspuns fără nicio citare validă devine automat „nu găsesc”.**
6. Întrebarea, răspunsul și durata se salvează în `copilot_messages`.

## 7. Citările în interfață

Fiecare citare apare ca o etichetă („Rider, pag. 3”). Click → fragmentul citat, cu fraza evidențiată, și „Deschide documentul”, care deschide PDF-ul la pagina respectivă (`#page=3`) sau, pentru documentele text, textul complet (P0). Deschiderea PDF-ului cu fraza evidențiată direct în pagină (PDF.js) e P1.

## 8. Ce nu face

- Nu execută acțiuni: nu trimite emailuri, nu modifică programul, nu aprobă nimic.
- Nu răspunde din cunoștințe generale („ce vreme e mâine în Cluj?” → „nu găsesc în documentele turneului”).
- Nu folosește documente restricționate pentru roluri care nu le pot vedea.

## 9. Cerințe

| ID | Cerință | Prioritate |
|---|---|---|
| CC-01 | Editorul de day sheet pentru tour manager și pagina programului | P0 |
| CC-02 | Link de partajare doar pentru citire, fără cont, cu contactele `team` | P0 |
| CC-03 | „Raportează o problemă” → `show_issues` | P0 |
| CC-04 | Indexarea documentelor din §5 (extragere, fragmentare, embedding-uri, versiuni) | P0 |
| CC-05 | Căutarea vectorială cu filtrul de vizibilitate în SQL | P0 |
| CC-06 | Răspunsul cu schema din §6, validarea citărilor și „nu găsesc” | P0 |
| CC-07 | Citările clickabile, cu fragmentul și PDF-ul deschis la pagină | P0 |
| CC-08 | Reindexarea programului la salvare, vizibilă în răspunsuri în cel mult 30 s | P0 |
| CC-09 | Regulile sălii (promovare, backstage, spațiul exterior) indexate | P0 |
| CC-10 | Rezumatul verificării Rider Auditor indexat | P1 |
| CC-11 | Căutare hibridă (vectorială + cuvinte) | P1 |
| CC-12 | Evidențierea frazei citate direct în PDF | P1 |
| CC-13 | Copierea programului de la concertul anterior | P1 |
| CC-14 | Ora de încărcare propusă din orele de pregătire ale sălii | P2 |
| CC-15 | Raportarea unei probleme direct din chat („notează: …”) | P2 |

## 10. API

| Metodă | Cale | Cine | Ce face |
|---|---|---|---|
| GET | `/api/concerts/{concert_id}/daysheet` | crew, artist, tour manager | programul, cu contactele permise rolului |
| PUT | `/api/concerts/{concert_id}/daysheet` | tour manager | salvează și reindexează |
| POST | `/api/concerts/{concert_id}/daysheet/share-token` | tour manager | generează sau regenerează link-ul |
| GET | `/api/public/daysheet/{share_token}` | public | programul, doar citire |
| POST | `/api/concerts/{concert_id}/issues` | crew, artist, tour manager | `{text, severity}` |
| POST | `/api/tours/{tour_id}/documents` | tour manager | încarcă un document `{kind, visibility, concert_id?, venue_id?}` → `index_document` |
| POST | `/api/copilot/ask` | crew, artist, tour manager | `{concert_id, question}` → răspunsul din §6 |
| GET | `/api/documents/{document_id}/file` | după vizibilitate | URL presemnat către PDF |

## 11. Interfață

- **Pagina concertului pentru echipă** (gândită pentru telefon, merge și pe laptop): programul ca listă de ore, cu ora curentă evidențiată și următorul punct în față; hotelul și contactele, cu apel direct prin atingere; butonul „Raportează o problemă”.
- **Chat-ul:** panou lateral pe laptop, buton plutitor care deschide ecranul de chat pe telefon. Sub fiecare răspuns, etichetele de citare. Răspunsurile „nu găsesc” au un stil distinct și, dacă există, sugestia de contact.
- **Editorul programului** (tour manager): rânduri oră + text, adăugare și reordonare, hotel, contacte cu vizibilitate, „Salvează”, „Copiază link-ul de partajare”.
- **Documentele turneului** (tour manager): lista documentelor, cu tip, vizibilitate, versiune și momentul indexării.

## 12. Criterii de acceptare

Pe `testdata/copilot_eval.json` (10–15 întrebări, dintre care 3 fără răspuns în documente):

```json
[ { "q": "La ce oră e soundcheck-ul la Cluj?", "role": "crew", "expected_docs": ["day_sheet:ecou-cluj"], "expected_contains": "16:30" },
  { "q": "Ce microfon folosește solistul în seara asta?", "role": "crew", "expected_docs": ["rider", "email:hala-somes"], "expected_contains": "Beta 58A" },
  { "q": "Putem pune un stand de merch afară?", "role": "crew", "expected_docs": ["venue_rules:hala-somes"], "expected_contains": "foaier" },
  { "q": "Unde parcăm autocarul?", "role": "crew", "unanswerable": true, "expected_contact": "Mihai P." },
  { "q": "Care e onorariul trupei pentru Cluj?", "role": "crew", "unanswerable": true } ]
```

Setul complet (15 întrebări, cu toate câmpurile) e în [D03 §2](../date-de-test/D03-crew-copilot.md); testele sunt în [T22](../teste/T22-crew-copilot.md).

- [ ] Cel puțin 80% din întrebările cu răspuns primesc răspunsul corect și citează toate documentele așteptate.
- [ ] Toate întrebările fără răspuns primesc „nu găsesc” (inclusiv onorariul, care există doar într-un contract `managers`, întrebat de un cont `crew`). La parcarea autocarului, răspunsul sugerează contactul de producție al sălii, cu citare din fișa ei, ca în studiul de caz.
- [ ] Niciun răspuns cu `not_found = false` nu e fără citare validă (test automat).
- [ ] O modificare în program (soundcheck mutat la 17:00) apare în răspuns în cel mult 30 s de la salvare.
- [ ] Link-ul de partajare funcționează fără login, nu arată chat-ul și nu arată contactele `managers`.
- [ ] O problemă raportată apare în `show_issues` și în raportul concertului ([20](20-show-report.md)).
- [ ] Răspunsul vine în cel mult 8 s.

## 13. Cazuri limită

- **Întrebare despre alt concert** decât cel deschis: dacă pomenește orașul sau sala, căutarea trece pe documentele acelui concert (§6), iar citarea arată concertul. Altfel, răspunsul vine din documentele concertului deschis.
- **Documente contradictorii** (program vechi și nou): versiunile înlocuite nu intră în căutare.
- **Întrebare în engleză:** răspunsul vine în limba întrebării; citările rămân aceleași.
- **Document fără text** (PDF scanat): nu se indexează; tour managerul vede motivul în lista de documente.

## 14. Ce nu intră

Bot pe Telegram sau WhatsApp (decis: totul în aplicația web), întrebări prin voce, acțiuni executate de agent, răspunsuri din internet.

## 15. Riscuri

| Risc | Răspuns |
|---|---|
| LLM-ul inventează | răspuns doar din fragmente, validarea citărilor, transformarea automată în „nu găsesc” |
| Scurgeri de documente restricționate | filtrul de vizibilitate în interogarea SQL + test automat cu rolul `crew` |
| Embedding-urile se descurcă prost cu româna | model multilingv; căutare hibridă cu cuvinte (P1) |
| Rețea instabilă la demo | în modul demo, răspunsurile la întrebările din scenariu sunt salvate și redate |

## 16. Întrebări deschise

1. Modelul de embeddings (local sau prin API) și pragul de similaritate se aleg și se calibrează la ora 0, respectiv după primele teste pe setul de evaluare.
