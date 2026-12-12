# TourMind · documentația pentru HackStage

| Folder | Ce conține | Se citește întâi |
|---|---|---|
| `prd/` | cele 10 PRD-uri: ce construim și cum | [00-overview.md](prd/00-overview.md) |
| `teste/` | strategia de testare și cazurile de test, câte un document pentru fiecare PRD | [T00-strategie.md](teste/T00-strategie.md) |
| `date-de-test/` | conținutul exact al fiecărui fișier din `testdata/` | [D00-index.md](date-de-test/D00-index.md) |

Fișierele din `testdata/` și codul (inclusiv codul testelor) se fac la eveniment, după aceste documente.

## Codul

| Folder | Ce e | Tehnologie |
|---|---|---|
| `apps/web` | pagina fanului, dashboard-ul, ecranele agenților | Next.js (TypeScript) |
| `services/api` | API-ul: autentificare, URL-uri presemnate, job-uri, agenți, SSE | FastAPI (Python 3.11) |
| `services/worker` | Tour Memory și agenții; preia job-uri din tabelul `jobs` | Python + LangGraph |
| `services/video` | compoziția și randarea clipurilor | Node + Remotion |
| `contracts/` | schema DB, schemele JSON, OpenAPI: **sursa de adevăr pentru formate** | |
| `infra/` | MinIO compilat din sursă și scriptul care creează bucket-urile | |
| `tests/` | testele pytest (`test_tc_…`), după [teste/](teste/T00-strategie.md) | pytest |

## Pornire pe o mașină curată

Ai nevoie de: Docker (cu Compose v2), Python 3.11, GNU make (pe Windows: `winget install ezwinports.make`), Node 22 (doar pentru lucrul local pe `apps/web` și `services/video`).

```sh
cp .env.example .env        # opțional: compose are valori implicite pentru tot, mai puțin cheile LLM
make up                     # construiește și pornește tot; prima dată compilează MinIO (câteva minute)
```

| Serviciu | Adresă |
|---|---|
| Web | http://localhost:3000 |
| API | http://localhost:8000/api/health · documentație: http://localhost:8000/docs |
| MinIO (S3) | http://localhost:9000 · consolă: http://localhost:9001 |
| Mailpit | http://localhost:8025 |
| Postgres | `localhost:5432` (utilizator, parolă și bază: `tourmind`) |

## Teste

```sh
make infra        # doar postgres, minio, mailpit + bucket-urile
make test-deps    # o singură dată
make test         # U + I + A
```

Celelalte ținte (`migrate`, `seed`, `reset`, `gen-types`, `test-e2e`, `eval`, `perf`, `check-testdata`) se completează în issue-urile lor; `make help` le listează.

## Randarea clipurilor (serviciul video)

`services/video` rulează Remotion (`POST /render`, `kind` = `video` sau `poster`). Browserul (Chrome Headless Shell) **nu e în imagine**: Remotion îl descarcă la prima randare. Pentru lucru local fără descărcare, setează `REMOTION_BROWSER_EXECUTABLE` la un Chrome Headless Shell existent. Testele de randare (`pytest -m render`, `tests/integration/test_tc_tmm_render_e2e.py`) rulează doar dacă variabila e setată și s-a făcut `npm ci` în `services/video`; altfel sunt omise.

## De ce MinIO e compilat din sursă

Imaginea oficială `minio/minio` nu mai e publicată pe Docker Hub, quay.io cere autentificare, iar binarele de pe `dl.min.io` au fost retrase. Repo-ul upstream e arhivat, așa că `infra/minio/Dockerfile` compilează ultimul release, `RELEASE.2025-10-15T17-29-55Z`. Imaginea compilată e publicată ca `ghcr.io/cata-g/tourmind-minio:RELEASE.2025-10-15T17-29-55Z`: `docker compose up` o descarcă de acolo, iar dacă nu o găsește, o compilează local (durează, mai ales pe o rețea lentă). În CI imaginea e păstrată în cache. Bucket-urile le creează `infra/minio-init` (Python + biblioteca `minio`), fără clientul `mc`.

## Timpi măsurați

Se completează din `make perf` ([00 §11](prd/00-overview.md)).

| Test | Rezultat | Condiții |
|---|---|---|
| `TC-TMI-27`: un clip de 30 s, de la `ingest_media` la ferestrele de semnale (limită: 60 s) | **3,1 s** | clip sintetic 320×240, laptop de dezvoltare, 16 nuclee. **De remăsurat cu footage real de telefon (1080p/4K) pe laptopul de demo**: transcodarea proxy-ului domină |
