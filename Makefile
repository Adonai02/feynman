.PHONY: install dev backend frontend test build eval usage

install:
	cd backend && uv sync
	cd backend && uv run playwright install chromium
	cd frontend && npm install

# Backend on :8000 and Vite on :5173 (proxying /api). Open http://localhost:5173
dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run uvicorn feynman.api.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

backend:
	cd backend && uv run uvicorn feynman.api.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

# Unit + integration tests; no network (FakeLLM).
test:
	cd backend && uv run pytest -q
	cd frontend && npx tsc -b

# Build the SPA; afterwards `make backend` alone serves it at http://localhost:8000
build:
	cd frontend && npm run build

# Live evals against Gemini. Needs GEMINI_API_KEY and FEYNMAN_EVAL_PDF_DIR.
eval:
	cd backend && uv run python -m evals.run_evals

usage:
	cd backend && uv run python -m feynman.cli usage
