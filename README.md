# AI Music Studio

**Turn any song into music you can play.**

AI Music Studio is a mobile-first web platform that turns audio you are authorised to use into
editable, playable music: sheet music, lead sheets, chord charts, a piano roll, MIDI and MusicXML.

> **Status: Phase 1 (Foundation) complete.** Accounts, the dark studio interface, the dashboard
> and the project library work end to end on real data. Audio import, AI transcription, notation,
> playback and export arrive in Phases 2 to 6. See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

| Dashboard | Library | Mobile |
|---|---|---|
| ![Dashboard](docs/screenshots/05-dashboard.png) | ![Library](docs/screenshots/04-library.png) | ![Mobile](docs/screenshots/06-mobile-dashboard.png) |

## Tech stack

- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, TanStack Query
- **Backend:** FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, Argon2id, JWT sessions
- **Database:** PostgreSQL 16
- **Tooling:** Docker Compose, pytest, ruff, mypy, ESLint, Vitest, Playwright

Architecture, schema and roadmap: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
API reference: [docs/API.md](docs/API.md), plus interactive docs at `/api/docs`.

## Quick start (Docker)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env
# Edit .env: set POSTGRES_PASSWORD and JWT_SECRET (e.g. `openssl rand -hex 32`)
docker compose up --build
```

- App: http://localhost:3000 (create an account on the sign-up page)
- API docs: http://localhost:8000/api/docs

Migrations run automatically when the backend container starts.

## Local development (without Docker)

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, PostgreSQL 16.

```bash
# 1. Database
createuser -s ams && createdb -O ams ams       # or use any Postgres you have
createdb -O ams ams_test                        # for the test suite

# 2. Backend  (http://localhost:8000)
cd backend
uv sync
export DATABASE_URL=postgresql+psycopg://ams:<password>@localhost:5432/ams
export JWT_SECRET=$(openssl rand -hex 32)
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# 3. Frontend  (http://localhost:3000), in another terminal
cd frontend
npm install
BACKEND_URL=http://localhost:8000 npm run dev
```

The frontend proxies `/api/*` to the backend, so the session cookie stays first-party.

## Quality checks

```bash
# Backend
cd backend
uv run ruff check . && uv run ruff format --check .
uv run mypy app
TEST_DATABASE_URL=postgresql+psycopg://ams:<password>@localhost:5432/ams_test uv run pytest

# Frontend
cd frontend
npm run lint && npm run typecheck && npm test && npm run build

# End-to-end (with backend and frontend running; needs Playwright + Chromium)
BASE_URL=http://localhost:3000 npm run test:e2e
```

CI runs all of the above (except end-to-end) on every push: `.github/workflows/ci.yml`.

## Configuration

All configuration is through environment variables; see [.env.example](.env.example).

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://...`) |
| `JWT_SECRET` | Token signing secret, at least 32 characters. **Required in production.** |
| `ENVIRONMENT` | `development`, `test` or `production` (production adds HSTS) |
| `COOKIE_SECURE` | `true` when served over HTTPS |
| `CORS_ORIGINS` | JSON list; only needed if the frontend calls the API cross-origin |
| `RATE_LIMIT_AUTH_PER_MINUTE`, `RATE_LIMIT_DEFAULT_PER_MINUTE` | Per-IP limits |
| `BACKEND_URL` | Where Next.js proxies `/api/*` (used at frontend build time) |

No third-party API keys are needed for Phase 1. Keys needed later (YouTube Data API, object
storage) are listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#5-external-services-that-need-api-keys).

## Deployment (Phase 1)

1. Provision PostgreSQL 16 and set `DATABASE_URL`.
2. Set `ENVIRONMENT=production`, a strong `JWT_SECRET`, `COOKIE_SECURE=true`.
3. Build and run both images (`backend/Dockerfile`, `frontend/Dockerfile`), with the frontend
   built using `--build-arg BACKEND_URL=<internal backend URL>`.
4. Put both behind an HTTPS reverse proxy (Caddy, Nginx, or a platform load balancer) that
   serves only the frontend publicly. The frontend proxies `/api`.
5. Back up the Postgres volume daily (`pg_dump`). A fuller deployment guide comes in Phase 8.

## Project layout

```
backend/    FastAPI app, Alembic migrations, pytest suite
frontend/   Next.js app, Vitest unit tests, Playwright e2e script
docs/       Architecture, API reference, screenshots
```

## Legal note

AI Music Studio does not download audio from YouTube or bypass DRM. YouTube links are used for
metadata and embedded playback only; transcription works on audio the user uploads and confirms
they are authorised to use. AI transcriptions are estimates and can be corrected by hand.
