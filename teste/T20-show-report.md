# TourMind · Teste · T20 · Show Report

| | |
|---|---|
| **PRD** | [20 · Show Report](../prd/20-show-report.md) |
| **Responsabil** | T2 |
| **Date** | reacțiile, cifrele și problemele de la Cluj ([D04](../date-de-test/D04-reactii-cluj.md)), biletele ([D01 §3](../date-de-test/D01-turneu-sali-bilete.md)), concertul live procesat ([D05](../date-de-test/D05-concert-live-si-asseturi.md)) |

## 1. Raportul de la Cluj (date demonstrative)

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-SR-01 | SR-01 | A | P0 | `POST /api/concerts/{ecou-cluj}/report`, apoi `GET` | 202, jobul `report_generate` se termină `done`; răspunsul validează cu `show_report.schema.json` |
| TC-SR-02 | SR-02 | I | P0 | Cifrele raportului | spectatori 1.200 / 1.200; participanți 186 (15,5%); 412 clipuri; 960 de poze; 94,4% sincronizate (din `demo_stats`); acoperire 79,9%; reacția medie 0,62; `data_label = 'demonstrativ'` |
| TC-SR-03 | SR-07 | I | P0 | Momentul serii, vârfurile, primele și ultimele piese | momentul serii: „refrenul piesei «Ecou»”, minutul 45 (`t = 2710`, 0,96); vârfurile marcate: Ecou 2710, Acasă 4680, Foc 2430; primele 3: Acasă (0,90), Ecou (0,88), Foc (0,81); cele mai slabe 2: Liniște (0,29), Scrisoare (0,33), cu `weakest_consecutive = true` |
| TC-SR-04 | SR-08 | I | P0 | Problemele echipei | 2 probleme, în ordinea orei: 15:40 `major` (circuitul de 32 A) și 16:42 `minor` (monitorul 3) |
| TC-SR-05 | SR-03 | E | P0 | Graficul curbei de energie | 14 segmente continue, cu golurile din [D04 §4](../date-de-test/D04-reactii-cluj.md) (curba nu coboară la zero în goluri); 14 benzi de piese pe axă, cu numele lor |
| TC-SR-06 | SR-04 | U | P0 | Lățimea benzii pentru fiecare nivel de încredere; ferestrele din Liniște și din Ecou | lățimea crește de la `high` la `medium` la `low`; banda e mai lată pe Liniște decât pe Ecou |
| TC-SR-07 | SR-06 | E | P0 | Barele pe piese | 14 bare, în ordinea setlistului, cu valorile din D04 și linia mediei la 0,62; nicio bară gri |
| TC-SR-08 | SR-05 | E | P0 | Click pe vârful de la minutul 45, ca tour manager | fereastra spune „Datele demonstrative nu au clipuri”; fără erori |
| TC-SR-09 | SR-01 | I | P0 | Generarea raportului de două ori | curba de la Cluj nu se recalculează (aceeași sumă de control); raportul nou îl înlocuiește pe cel vechi în interfață |

## 2. Raportul concertului live

Concertul `ecou-demo`, după procesarea footage-ului și `status = 'done'`.

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-SR-10 | SR-03, SR-06 | E | P0 | Curba și barele | curba are goluri exact unde nu există clipuri cu sunet; `live-2` apare gri, cu „date insuficiente” |
| TC-SR-11 | SR-05 | E | P0 | Click pe cel mai înalt vârf, ca tour manager | se deschid clipurile momentului, fiecare pornit la cel mult 1 s de secunda vârfului |
| TC-SR-12 | SR-05 | A | P0 | `GET /api/concerts/{ecou-demo}/moments?t={vârf}` ca artist, ca tour manager și ca label | artistul nu primește clipurile personei `fara-promo`; tour managerul le primește; label-ul primește 403 |
| TC-SR-13 | SR-02 | I | P0 | Cifrele raportului live | participanții, clipurile și procentul sincronizat sunt calculate din `media` (nu din `demo_stats`); `data_label = 'real'` |
| TC-SR-14 | SR-01 | E | P0 | Butonul „Generează raportul” cât timp concertul e `today` | butonul e inactiv; devine activ după „Concertul s-a încheiat” |

## 3. Rezumatul

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-SR-15 | SR-09 | U | P0 | `FakeLLM` întoarce un rezumat cu un număr care nu e în JSON (de exemplu „0,67” pentru Ecou; atenție, „0,71” există în JSON: e media piesei „Doi”), de două ori | se respinge, se reîncearcă o dată cu lista numerelor greșite, apoi se folosește șablonul; rezumatul final are doar numere din JSON |
| TC-SR-16 | SR-09 | U | P0 | `FakeLLM` indisponibil | rezumatul din șablon, fără așteptare |
| TC-SR-17 | SR-09 | L | P0 | Modelul real, de 5 ori, pe JSON-ul de la Cluj | toate rezumatele finale au cel mult 120 de cuvinte, sunt în română și au doar numere din JSON; în cel puțin 4 din 5 rulări nu e nevoie de șablon; fiecare are cel mult o recomandare |

## 4. Cazuri limită

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-SR-18 | SR-01 | I | P0 | Un concert de test fără niciun material, `done` | raportul se generează cu antetul, setlistul cântat și problemele echipei, plus mesajul „Nu există materiale de la public pentru acest concert” |
| TC-SR-19 | SR-07 | U | P0 | Un raport în care toate piesele au „date insuficiente” | primele 3 și cele mai slabe 2 nu apar; rezumatul spune că datele nu ajung pentru o comparație |

## 5. Cerințele P1

| ID | Acoperă | Tip | Prio | Scenariu | Rezultat așteptat |
|---|---|---|---|---|---|
| TC-SR-20 | SR-10 | I | P1 | Un `montage_tour` reușit pe `ecou-demo` | se creează automat un job `report_generate` |
| TC-SR-21 | SR-11 | I | P1 | Verificarea Rider Auditor pentru Hala Someș, cu o verificare roșie marcată rezolvată | raportul de la Cluj arată doar verificarea roșie nerezolvată |

<!-- acoperire -->
## 6. Acoperire

Cerințe P0 și P1: 11, toate acoperite de cel puțin un test. Cerințe P2: 3, fără teste la hackathon ([T00 §7](T00-strategie.md)).

| Cerință | Prioritate | Teste |
|---|---|---|
| SR-01 | P0 | TC-SR-01, TC-SR-09, TC-SR-14, TC-SR-18 |
| SR-02 | P0 | TC-SR-02, TC-SR-13 |
| SR-03 | P0 | TC-SR-05, TC-SR-10 |
| SR-04 | P0 | TC-SR-06 |
| SR-05 | P0 | TC-SR-08, TC-SR-11, TC-SR-12 |
| SR-06 | P0 | TC-SR-07, TC-SR-10 |
| SR-07 | P0 | TC-SR-03, TC-SR-19 |
| SR-08 | P0 | TC-SR-04 |
| SR-09 | P0 | TC-SR-15, TC-SR-16, TC-SR-17 |
| SR-10 | P1 | TC-SR-20 |
| SR-11 | P1 | TC-SR-21 |
| SR-12 | P2 | fără test la hackathon |
| SR-13 | P2 | fără test la hackathon |
| SR-14 | P2 | fără test la hackathon |
