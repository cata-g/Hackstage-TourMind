# contracts/

Sursa de adevăr pentru formate ([00 §14](../prd/00-overview.md)). Orice schimbare de schemă se face întâi aici, apoi în cod.

| Folder | Conținut | Issue |
|---|---|---|
| `db/migrations/` | migrațiile SQL, în ordine (`0001_init.sql` …) | #2 |
| `json/` | schemele JSON din [02 §7](../prd/02-date-comune.md); `json/examples/`: exemplul din PRD (`.valid.json`) și o variantă stricată (`.invalid.json`) pentru fiecare | #3 |
| `data/` | `equipment_aliases.json`, `equipment_equivalents.json` | #9 |
| `api/openapi.yaml` | generat din FastAPI de `make gen-types` | #3, #4 |

## Tipurile generate (`make gen-types`)

Din fiecare schemă din `json/` se generează modele Pydantic v2 în `services/api/app/contracts/` și `services/worker/contracts/` (`from contracts.show_report import ShowReport` în worker) și tipuri TypeScript în `apps/web/src/contracts/json/`. Tot `make gen-types` exportă `api/openapi.yaml` din FastAPI și `apps/web/src/contracts/api.d.ts` din el.

Fișierele generate intră în git și nu se editează de mână. După orice schimbare de schemă sau de API rulezi `make gen-types`; CI (`make check-types`, TC-DAT-10) pică dacă nu sunt la zi. Ai nevoie de `make test-deps` și de `npm ci` în `apps/web`.
