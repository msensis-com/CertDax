VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo "dev")

export AGENT_VERSION = $(VERSION)

.PHONY: build up down restart pull logs

build:
	docker compose build --build-arg AGENT_VERSION=$(VERSION)

up:
	docker compose up -d

down:
	docker compose down

restart: build up

pull:
	docker compose pull

logs:
	docker compose logs -f
