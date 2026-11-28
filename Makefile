.PHONY: up down logs ps test test-backend test-frontend lint fmt api web

up:            ## Start the full stack in Docker
	docker compose up --build -d

down:          ## Stop the stack
	docker compose down

logs:          ## Follow logs
	docker compose logs -f api worker frontend

ps:
	docker compose ps

test: test-backend test-frontend

test-backend:  ## Backend tests (integration tests need the stack: make up)
	cd backend && RUN_INTEGRATION=1 uv run pytest -q

test-frontend:
	cd frontend && pnpm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
	cd frontend && pnpm lint && pnpm format:check && pnpm typecheck

fmt:
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && pnpm format

api:           ## Run the API on your machine (Postgres/Redis from Docker)
	cd backend && uv run uvicorn app.main:app --reload --port 8000

web:           ## Run the frontend on your machine
	cd frontend && pnpm dev
