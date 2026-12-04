# Development status

_Last updated: 2026-12-04_

| Phase | Status |
|---|---|
| 1. Foundation | ✅ Complete and tested |
| 2. Import Studio | ⏭ Next |
| 3. AI Transcription Engine | Not started |
| 4. Music Studio | Not started |
| 5. Chords & Transposition | Not started |
| 6. Export | Not started |
| 7. PWA & Mobile | Not started |
| 8. Production | Not started |

## Phase 1: Foundation

### Implemented
- **Repository & tooling:** monorepo with `backend/` and `frontend/`, Docker Compose, `.env.example`, GitHub Actions CI.
- **Backend (FastAPI):** app factory, structured error responses, input validation and sanitisation (control characters stripped; keys, tempos and time signatures validated), security headers, per-IP rate limiting, health check, OpenAPI docs at `/api/docs`.
- **Database:** PostgreSQL with SQLAlchemy 2 and Alembic. 20 tables: the 18 from the brief plus `auth_sessions` (revocable logins) and `library_folders` (folders). UUID keys, FKs with cascades, indexes, timestamps, soft delete. Instrument catalogue seeded.
- **Authentication:** register, login, logout (server-side revocation), current user. Argon2id hashing, HttpOnly SameSite cookie or Bearer token, timing-safe failure for unknown emails, stale cookies cleared on 401, open-redirect-safe `next` parameter, signed-out route guard (`proxy.ts`).
- **Projects:** create, read, update (rename, favourite, folder, key, tempo, time signature, artist, instrument), soft delete, duplicate (copies tracks, notes, sections, chords and lyrics, with section references remapped), "last opened" tracking, JSON bundle export.
- **Library:** folders (create, rename, nest with cycle protection, delete with projects moved to the root), search by title/artist, filter by favourite, key, instrument, folder and creation date, sorting, pagination.
- **Dashboard:** welcome section, New project, stats, recent projects, favourites, processing queue, recently imported, saved sheet music, storage usage against plan quota. All from live data.
- **Settings:** profile and studio preferences (chord notation, enharmonic spelling, default instrument, paper size, audio retention, theme) persisted per user.
- **UI:** dark studio design system using the brief's tokens; reusable Button, fields, Modal (focus-trapped), Confirm dialog, Toasts, Cards, Badges; responsive sidebar on desktop/tablet, bottom navigation on phones; reduced-motion support.
- **Honest placeholders:** Import buttons, Import nav item and the Sheet music / Piano roll / Chords / Export tabs are visibly marked with the phase that delivers them; none pretend to work.

### Database changes
- `0001_initial_schema`: all 20 tables, constraints and indexes.
- `0002_seed_instruments`: 7 playback instruments (grand piano, electric piano, acoustic guitar, electric guitar, bass, strings, synthesiser).

### Tests performed and results
| Check | Result |
|---|---|
| Backend `ruff check` + `ruff format --check` | ✅ pass |
| Backend `mypy --strict` (app) | ✅ no issues in 33 files |
| Backend `pytest` against real PostgreSQL 16 (auth, permissions, data isolation, validation, rate limiting, projects, duplication, export bundle, folders, dashboard, preferences, migration down/up) | ✅ 29 passed |
| Frontend ESLint + `tsc --noEmit` | ✅ pass |
| Frontend Vitest (API client, error mapping, redirect safety, filters, components, auth form) | ✅ 20 passed |
| Frontend production build (`next build`) | ✅ pass |
| End-to-end Playwright run, local servers and full Docker Compose stack: register → dashboard → create/edit/favourite project → folders → search/filter → rename/duplicate/move/export/delete → settings persist → logout → login redirect → mobile layout without horizontal overflow, no page errors | ✅ 22 checks passed |
| `docker compose up` (db, backend with migrations, frontend) health checks | ✅ healthy |

### Outstanding issues / notes
- Rate limiting is in-process (per API instance). Switch to Redis when there is more than one backend replica (planned with Redis in Phase 3).
- Light theme is a stored preference only; the UI is dark-only until a later phase, as the brief allows.
- `pricing/` and `admin/` routes are deferred to Phase 8 (subscriptions table exists).
- No email verification or password reset yet (needs an email provider; planned before public launch).
- Next.js keeps recently visited pages mounted but hidden (Cache Components). Transient UI (menus, dialogs, password fields) is reset on hide; tests query visible elements only.

## Next: Phase 2, Import Studio
Object storage (MinIO in Docker, S3-compatible in production), audio upload with drag-and-drop, format/size validation and progress, microphone recording with pause/resume, waveform preview and duration detection, YouTube URL validation + metadata (needs a **YouTube Data API key**) with embedded playback, rights confirmation, and the `/api/import/*` endpoints.
