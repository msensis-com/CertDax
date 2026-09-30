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

.PHONY: help setup up down clean logs ps restart pull rebuild verify upgrade recovery-export recovery-restore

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
	@echo "  make verify    - verify image cosign signatures (TAG=latest)"
	@echo "  make upgrade   - verify signatures, pull latest images, restart"
	@echo ""
	@echo "  make recovery-export FILE=<path>"
	@echo "                 - export the openbao recovery file (unseal"
	@echo "                   shares + root token) so you can restore the"
	@echo "                   stack after a disk loss. Default path:"
	@echo "                   certdax-recovery-<UTC-timestamp>.json"
	@echo "  make recovery-restore FILE=<path>"
	@echo "                 - restore a recovery file into a fresh"
	@echo "                   openbao-keys volume on this host. Use '-'"
	@echo "                   for FILE to read from stdin (e.g. piped"
	@echo "                   through gpg -d)."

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

# Verify the published images carry a valid cosign signature for
# certdax.com/cosign.pub. TAG defaults to "latest".
verify:
	@./verify-images.sh $(or $(TAG),latest)

# Refuse to (re)start the stack unless every image signature verifies.
upgrade:
	@./verify-images.sh $(or $(TAG),latest)
	docker compose pull
	docker compose up -d

recovery-export:
	@./openbao/recovery.sh export $(FILE)

recovery-restore:
	@if [ -z "$(FILE)" ]; then \
		echo "FILE=<path> is required (use FILE=- to read from stdin)"; \
		exit 1; \
	fi
	@./openbao/recovery.sh restore $(FILE) $(if $(FORCE),--force,)
