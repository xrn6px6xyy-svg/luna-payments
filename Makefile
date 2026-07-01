.PHONY: up down clean logs smoke test migrate

up:
	docker compose up --build -d

down:
	docker compose down

clean:
	docker compose down -v

logs:
	docker compose logs -f api consumer

smoke:
	bash scripts/smoke.sh

migrate:
	docker compose run --rm migrate

test:
	pytest -q
