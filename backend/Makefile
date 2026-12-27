# Run from backend/ (time4padel/backend)
UV := uv
PYTHON := $(UV) run

.PHONY: sync dev-users dev-venues dev-bookings dev-admin dev-gateway dev-all lint ruff mypy

sync:
	$(UV) sync --all-packages

# Local development (separate processes on different ports)
dev-users:
	cd services/users && $(UV) run uvicorn app.main:app --reload --port 8001

dev-venues:
	cd services/venues && $(UV) run uvicorn app.main:app --reload --port 8002

dev-bookings:
	cd services/bookings && $(UV) run uvicorn app.main:app --reload --port 8003

dev-admin:
	cd services/admin && TIME4PADEL_AUTH_MODE=dev T4P_ADMIN_ALLOW_DEV=true $(UV) run uvicorn app.main:app --reload --port 8004

# Serves ../../time-for-padel/dist + proxies /api → 8001/8002/8003/8004 (build the frontend first)
dev-gateway:
	cd gateway && $(UV) run uvicorn app.main:app --reload --port 9000

# Start API + gateway (needs 5 terminals, or a process manager)
dev-all:
	@echo "Terminal 1: make dev-users    (8001)"
	@echo "Terminal 2: make dev-venues   (8002)"
	@echo "Terminal 3: make dev-bookings (8003)"
	@echo "Terminal 4: make dev-admin    (8004)"
	@echo "Terminal 5: make dev-gateway  (9000) — open http://127.0.0.1:9000"

lint: ruff

ruff:
	$(UV) run ruff check shared services

# Each project has a package `app` — run from that service directory.
mypy:
	MYPYPATH=shared/time4padel_shared/src $(UV) run mypy -p time4padel_shared
	cd services/users && MYPYPATH=../../shared/time4padel_shared/src $(UV) run mypy -p app
	cd services/venues && MYPYPATH=../../shared/time4padel_shared/src $(UV) run mypy -p app
	cd services/bookings && MYPYPATH=../../shared/time4padel_shared/src $(UV) run mypy -p app
