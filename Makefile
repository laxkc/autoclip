# AutoClip local dev. `make dev` runs API + worker + web dashboard.
WORKER_DIR = apps/worker
WEB_DIR = apps/web
export AUTOCLIP_API_PORT ?= 8787

.PHONY: dev api worker web sync test

sync:
	cd $(WORKER_DIR) && uv sync
	cd $(WEB_DIR) && npm install

api:
	cd $(WORKER_DIR) && uv run autoclip-api

worker:
	cd $(WORKER_DIR) && uv run autoclip-worker

web:
	cd $(WEB_DIR) && npm run dev

dev:
	$(MAKE) -j3 api worker web

test:
	cd $(WORKER_DIR) && uv run pytest
