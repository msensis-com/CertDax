# CertDax — convenience targets so first-time setup is one command.
#
# Why a Makefile: docker-compose reads .env *before* any container
# starts, so DB_PASSWORD / SECRET_KEY / VAULT_DEV_ROOT_TOKEN must
# exist on disk when ``docker compose up`` is invoked. We can't move
# secret generation into a service that runs as part of the stack —
# Postgres would already have initialised its superuser with the
# wrong password by then. Hence: this Makefile wraps bootstrap.sh
# so the user only needs ``make up``.
#
# Windows users without ``make``: see setup.cmd, or run
# ``.\bootstrap.ps1; docker compose up -d`` manually.

.PHONY: help setup up down clean logs ps restart pull rebuild upgrade

help:
	@echo "CertDax targets:"
	@echo "  make setup     - generate .env with random secrets (idempotent)"
	@echo "  make up        - setup + docker compose up -d"
	@echo "  make down      - docker compose down"
	@echo "  make clean     - docker compose down -v (wipes volumes)"
	@echo "  make logs      - docker compose logs -f"
	@echo "  make ps        - docker compose ps"
	@echo "  make restart   - docker compose restart"
	@echo "  make pull      - docker compose pull"
	@echo "  make rebuild   - docker compose up -d --build"
	@echo "  make upgrade   - pull latest images and restart containers"

# bootstrap.sh is idempotent — second run is a no-op unless --force.
setup:
	@./bootstrap.sh

up: setup
	docker compose up -d

down:
	docker compose down

clean:
	docker compose down -v

logs:
	docker compose logs -f

ps:
	docker compose ps

restart:
	docker compose restart

pull:
	docker compose pull

rebuild:
	docker compose up -d --build

upgrade:
	docker compose pull
	docker compose up -d
