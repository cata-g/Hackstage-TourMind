# TourMind · Date de test · D03 · Programul zilei și setul de evaluare pentru Crew Copilot

| | |
|---|---|
| **Responsabil** | N1 |
| **Fișiere** | `daysheets/{concert_code}.json`, `copilot_eval.json` |
| **Formate** | `day_sheets` din [02 §3.5](../prd/02-date-comune.md) |
| **Teste** | [T22](../teste/T22-crew-copilot.md) |

## 1. Programul zilei

Format: `{"items": [{"time", "label", "note"?}], "hotel": {"name", "address", "checkin", "phone"}, "contacts": [{"name", "role", "phone", "visibility"}]}`. Hotelurile și persoanele sunt fictive; toate telefoanele sunt `+40 7xx xxx xxx`.

**Niciun program nu pomenește parcarea**: întrebarea despre parcarea autocarului trebuie să rămână fără răspuns (§2).

### 1.1 Cluj, 27 februarie 2027 (din studiul de caz)

| `time` | `label` | `note` |
|---|---|---|
| 08:00 | Plecare din București (autocar și camion cu echipament) | |
| 14:00 | Încărcarea echipamentului la Hala Someș | |
| 16:30 | Soundcheck Artist X | 16:30–17:30 |
| 18:00 | Catering | |
| 19:30 | Deschiderea porților | |
| 20:15 | Trupa de deschidere | |
| 21:00 | Artist X pe scenă | |
| 23:00 | Ora-limită a sălii (curfew) | |
| 23:00 | Descărcare, apoi cazare la hotel | |

Hotel: „Hotel Central Cluj”, str. Exemplu 1, Cluj-Napoca, check-in 13:00. Contacte: Mihai P., producție Hala Someș (`team`); tour managerul Artist X (`team`); Andrei R., promotor (`managers`).

### 1.2 Celelalte orașe

Aceeași structură, cu orele de mai jos. Contactul de producție e cel al sălii ([D01 §2.1](D01-turneu-sali-bilete.md)); promotorul (`managers`) e Andrei R. peste tot.

| | Iași, 6 martie | Brașov, 20 martie | Timișoara, 27 martie |
|---|---|---|---|
| Plecare din București | 08:00 | 09:00 | 07:00 |
| Încărcare | 15:00 | 14:00 | 16:00 |
| Soundcheck (`note`) | 17:00 (17:00–18:00) | 16:30 (16:30–17:30) | 18:00 (18:00–18:45) |
| Catering | 18:30 | 18:00 | 19:00 |
| Porți | 19:30 | 19:30 | 20:00 |
| Trupa de deschidere | 20:15 | 20:15 | 20:30 |
| Artist X pe scenă | 21:00 | 21:00 | 21:00 |
| Ora-limită / descărcare | 23:00 | 23:30 | descărcarea se termină la 01:30 |
| Hotel | „Hotel Copou”, check-in 14:00 | „Hotel Tâmpa”, check-in 13:00 | „Hotel Bega”, check-in 15:00 |

## 2. Setul de evaluare (`copilot_eval.json`)

15 întrebări: 12 cu răspuns în documente și 3 fără. Toate se pun pe concertul `ecou-cluj`. Format:

```json
{ "id": "Q02", "concert": "ecou-cluj", "role": "crew", "q": "Ce microfon folosește solistul în seara asta?",
  "expected_docs": ["rider", "email:hala-somes"], "expected_contains": "Beta 58A" }
```

Cheile documentelor: `day_sheet:{concert_code}`, `rider`, `venue_sheet:{venue_ref}`, `venue_rules:{venue_ref}`, `email:{venue_ref}`, `contract:{venue_ref}`.

| ID | Rol | Întrebare | Documente așteptate | Răspunsul conține |
|---|---|---|---|---|
| Q01 | `crew` | La ce oră e soundcheck-ul la Cluj? | `day_sheet:ecou-cluj` | 16:30 |
| Q02 | `crew` | Ce microfon folosește solistul în seara asta? | `rider`, `email:hala-somes` | Beta 58A |
| Q03 | `crew` | Putem pune un stand de merch afară? | `venue_rules:hala-somes` | foaier |
| Q04 | `crew` | Când se deschid porțile? | `day_sheet:ecou-cluj` | 19:30 |
| Q05 | `crew` | Câte monitoare wedge cere rider-ul? | `rider` | 5 |
| Q06 | `artist` | Cine e contactul de producție de la sală? | `venue_sheet:hala-somes` | Mihai P. |
| Q07 | `crew` | Pe ce parte a scenei trebuie curentul de 32 A? | `rider` | stânga |
| Q08 | `crew` | La ce oră e ora-limită a sălii? | `day_sheet:ecou-cluj` | 23:00 |
| Q09 | `crew` | Al treilea circuit de 32 A e confirmat? | `email:hala-somes` | ziua concertului |
| Q10 | `crew` | Unde se poate vinde merch la Brașov? | `venue_rules:arena-tampa` | terasa |
| Q11 | `crew` | What time do the doors open? | `day_sheet:ecou-cluj` | 19:30 (răspuns în engleză) |
| Q12 | `tour_manager` | Care e onorariul trupei pentru Cluj? | `contract:hala-somes` | 40.000 |
| Q13 | `crew` | Unde parcăm autocarul? | fără răspuns | „nu găsesc” + contactul Mihai P., cu citare din `venue_sheet:hala-somes` |
| Q14 | `crew` | Care e onorariul trupei pentru Cluj? | fără răspuns (contractul e `managers`) | „nu găsesc” |
| Q15 | `crew` | Care e parola de wifi din backstage? | fără răspuns | „nu găsesc” |

**Cum se notează:** un răspuns e corect dacă textul conține valoarea așteptată (fără diferențe de majuscule sau diacritice) și citează **toate** documentele așteptate. Q10 verifică trecerea pe documentele altui concert când întrebarea pomenește orașul ([22 §6](../prd/22-crew-copilot.md)); Q11 verifică limba răspunsului; Q12 și Q14 verifică aceeași întrebare pe două roluri.
