# AI Music Studio

**Turn any song into music you can play.**

AI Music Studio is a mobile-first web platform that turns audio you are authorised to use into
editable, playable music: sheet music, lead sheets, chord charts, a piano roll, MIDI and MusicXML.

> **Status: Phases 1–2 complete.** Accounts, the dark studio interface, the dashboard, the project
> library and the Import Studio (audio upload, microphone recording, YouTube links) work end to end
> on real data. AI transcription, notation, playback and export arrive in Phases 3 to 6.
> See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

| Dashboard | Library | Mobile |
|---|---|---|
| ![Dashboard](docs/screenshots/05-dashboard.png) | ![Library](docs/screenshots/04-library.png) | ![Mobile](docs/screenshots/06-mobile-dashboard.png) |

| Import: upload | Project sources | Mobile import |
|---|---|---|
| ![Upload](docs/screenshots/p2-01-upload-ready.png) | ![Sources](docs/screenshots/p2-02-project-sources.png) | ![Mobile import](docs/screenshots/p2-05-mobile-import.png) |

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
# Edit .env: set POSTGRES_PASSWORD, JWT_SECRET (e.g. `openssl rand -hex 32`) and S3_SECRET_ACCESS_KEY
docker compose up --build
```

- App: http://localhost:3000 (create an account on the sign-up page)
- API docs: http://localhost:8000/api/docs
- MinIO console (stored audio): http://localhost:9001 (user `S3_ACCESS_KEY_ID`, password `S3_SECRET_ACCESS_KEY`)

Migrations run automatically when the backend container starts.

## Local development (without Docker)

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, PostgreSQL 16, FFmpeg (`ffmpeg` and `ffprobe` on `PATH`).

```bash
# 1. Database
createuser -s ams && createdb -O ams ams       # or use any Postgres you have
createdb -O ams ams_test                        # for the test suite

# 2. Backend  (http://localhost:8000)
cd backend
uv sync
export DATABASE_URL=postgresql+psycopg://ams:<password>@localhost:5432/ams
export JWT_SECRET=$(openssl rand -hex 32)
export STORAGE_BACKEND=local LOCAL_STORAGE_PATH=./storage   # or point S3_* at MinIO/S3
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
BASE_URL=http://localhost:3000 AUDIO_FILE=/path/to/short.wav node e2e/import.mjs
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
| `STORAGE_BACKEND` | `s3` (MinIO, AWS S3, Cloudflare R2…) or `local` (a folder; development and tests) |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION`, `S3_CREATE_BUCKET` | Object storage. Credentials stay on the backend; the browser only gets short-lived signed URLs |
| `LOCAL_STORAGE_PATH` | Folder for `STORAGE_BACKEND=local` |
| `MAX_UPLOAD_BYTES`, `MAX_AUDIO_DURATION_SECONDS` | Upload limits (default 100 MB, 20 minutes) |
| `SIGNED_URL_TTL_SECONDS` | Lifetime of playback links (default 900) |
| `CLEANUP_INTERVAL_MINUTES` | How often expired audio is purged (default 60; `0` disables the in-process loop) |
| `YOUTUBE_API_KEY` | Optional YouTube Data API v3 key. Without it, oEmbed gives title, channel and thumbnail but no duration |

No third-party API key is required for Phases 1–2. Keys for later phases are listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#5-external-services-that-need-api-keys).

## Deployment (Phases 1–2)

1. Provision PostgreSQL 16 and set `DATABASE_URL`.
2. Set `ENVIRONMENT=production`, a strong `JWT_SECRET`, `COOKIE_SECURE=true`.
3. Build and run both images (`backend/Dockerfile`, `frontend/Dockerfile`), with the frontend
   built using `--build-arg BACKEND_URL=<internal backend URL>`.
4. Put both behind an HTTPS reverse proxy (Caddy, Nginx, or a platform load balancer) that
   serves only the frontend publicly. The frontend proxies `/api`.
5. Provide an S3-compatible bucket (private; no public access) and set the `S3_*` variables.
   The backend image already includes FFmpeg.
6. Back up the Postgres volume daily (`pg_dump`). A fuller deployment guide comes in Phase 8.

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
