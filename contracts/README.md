# contracts/

Sursa de adevăr pentru formate ([00 §14](../prd/00-overview.md)). Orice schimbare de schemă se face întâi aici, apoi în cod.

| Folder | Conținut | Issue |
|---|---|---|
| `db/migrations/` | migrațiile SQL, în ordine (`0001_init.sql` …) | #2 |
| `json/` | schemele JSON din [02 §7](../prd/02-date-comune.md) | #3 |
| `data/` | `equipment_aliases.json`, `equipment_equivalents.json` | #9 |
| `api/openapi.yaml` | generat din FastAPI de `make gen-types` | #4 |
