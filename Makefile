# TourMind tasks. Targets marked "#N" are filled in by that issue.
# Recipes stay single-command so they run the same under cmd.exe (Windows) and sh (CI).

PY ?= python
COMPOSE ?= docker compose

.PHONY: help up infra down logs ps test-deps test test-e2e eval perf \
        migrate seed reset check-testdata gen-types check-types

help:
	@echo up            - build and start the whole stack
	@echo infra         - start only postgres, minio, mailpit and create the buckets
	@echo down          - stop the stack, keep volumes
	@echo test-deps     - install the python test dependencies
	@echo test          - U + I + A tests, needs make infra
	@echo test-e2e      - Playwright smoke and E tests (apps/web)
	@echo migrate seed reset check-testdata gen-types check-types test-e2e eval perf

up:
	$(COMPOSE) up -d --build --wait

infra:
	$(COMPOSE) up -d --build --wait postgres minio mailpit
	$(COMPOSE) run --rm --build minio-init

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

ps:
	$(COMPOSE) ps -a

test-deps:
	$(PY) -m pip install -r tests/requirements.txt

test:
	$(PY) -m pytest

migrate:
	$(PY) scripts/migrate.py

seed:
	@echo not implemented yet - see issue 14

reset:
	@echo not implemented yet - see issue 14

check-testdata:
	@echo not implemented yet - see issue 48

# contracts/json -> Pydantic (api, worker) + TypeScript (web); FastAPI -> openapi.yaml -> api.d.ts (#3, 02 §7).
# Needs make test-deps and `npm ci` in apps/web.
gen-types:
	$(PY) scripts/gen_types.py

# TC-DAT-10: fails when a generated file is out of date (CI)
check-types:
	$(PY) scripts/gen_types.py --check

# Playwright (T00 §2): needs Node 22 and `npx playwright install --with-deps chromium webkit` once in apps/web
test-e2e:
	npm --prefix apps/web run test:e2e

# L tests (T00 §2): the real model, key and model from .env (#5); needs make infra. Prints "x din y" per test.
eval:
	$(PY) -m pytest -m llm -s -o addopts=-ra

perf:
	$(PY) -m pytest -m perf -s -o addopts=-ra
