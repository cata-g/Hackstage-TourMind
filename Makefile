# TourMind tasks. Targets marked "#N" are filled in by that issue.
# Recipes stay single-command so they run the same under cmd.exe (Windows) and sh (CI).

PY ?= python
COMPOSE ?= docker compose

.PHONY: help up infra down logs ps test-deps test test-e2e eval perf \
        migrate seed reset check-testdata gen-types

help:
	@echo up            - build and start the whole stack
	@echo infra         - start only postgres, minio, mailpit and create the buckets
	@echo down          - stop the stack, keep volumes
	@echo test-deps     - install the python test dependencies
	@echo test          - U + I + A tests, needs make infra
	@echo migrate seed reset check-testdata gen-types test-e2e eval perf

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
	@echo not implemented yet - see issue 2

seed:
	@echo not implemented yet - see issue 14

reset:
	@echo not implemented yet - see issue 14

check-testdata:
	@echo not implemented yet - see issue 48

gen-types:
	@echo not implemented yet - see issue 3

test-e2e:
	@echo not implemented yet - see issue 6

eval:
	$(PY) -m pytest -m llm

perf:
	@echo not implemented yet - see issue 47
