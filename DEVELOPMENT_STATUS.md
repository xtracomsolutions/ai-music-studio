# Development status

_Last updated: 2026-12-04_

| Phase | Status |
|---|---|
| 1. Foundation | ✅ Complete and tested |
| 2. Import Studio | ✅ Complete and tested (PR) |
| 3. AI Transcription Engine | ⏭ Next |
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

## Phase 2: Import Studio

### Implemented
- **Object storage:** one storage interface with an S3 backend (MinIO in Docker Compose; AWS S3, R2 or any S3-compatible store in production) and a local-folder backend for development and tests. Keys are namespaced per user and project. Credentials never reach the browser.
- **Secure playback:** audio is streamed by the API through short-lived HMAC-signed URLs (15 min default) with HTTP Range support, so players can seek. Another user's sources return 404.
- **Audio upload:** drag-and-drop on desktop, the native file picker on phones, client-side format/size checks, real upload progress (XHR), cancel, a local waveform and duration preview before upload, and a rights-confirmation checkbox that the API also enforces.
- **Server-side validation:** files are streamed to disk with a hard size limit (also rejected early from `Content-Length`), identified by content with `ffprobe` (MP3, WAV, M4A/AAC, FLAC, OGG/Opus, WebM; a renamed text file is rejected), checked for maximum duration and the user's storage quota, decoded once with `ffmpeg` for 800-point waveform peaks and the real duration, and SHA-256 checksummed.
- **Microphone recording:** permission handling, live input level meter, timer, pause/resume, stop, preview with waveform, discard, and save to a new or existing project. Picks a recorder format the browser supports (WebM/Opus, OGG, MP4/AAC).
- **YouTube links (authorised methods only):** URL parsing for watch, youtu.be, shorts, embed and live links (host whitelist), metadata from the YouTube Data API v3 when a key is set or oEmbed otherwise, privacy-enhanced embedded player, not-embeddable and unavailable videos reported clearly. **No audio is downloaded from YouTube.**
- **Upload management:** every import goes to a new project (title from the file, recording time or video) or an existing one. The project overview lists its sources with format, codec, duration, size, sample rate, channels, waveform playback and delete. Dashboard Import buttons and the Import nav item now open the Import Studio.
- **Retention:** each stored source gets `retain_until` from the user's audio-retention preference. A cleanup task (hourly inside the API, or `python -m app.tasks.cleanup` from cron) deletes expired audio, audio of projects deleted more than 30 days ago, and stale temp files.

### Database changes
- `0003_source_media_import_fields`: `source_media` gains `uploaded_by_id` (FK to users), `container_format`, `codec`, `waveform_peaks` (JSONB) and an index on `retain_until`. Downgrade tested.

### Tests performed and results
| Check | Result |
|---|---|
| Backend `ruff` + `mypy --strict` | ✅ pass |
| Backend `pytest` with real PostgreSQL and real FFmpeg on generated WAV, MP3, FLAC, M4A, OGG and WebM files (all Phase 1 tests plus: format detection by content, fake/empty/oversized/too-long files, quota, rights confirmation, ownership, recordings without a duration header, signed URLs incl. expiry/tampering and Range requests, delete, retention cleanup, YouTube URL parsing and both metadata paths with mocked HTTP, S3 backend against a moto S3 server, migration down/up) | ✅ 84 passed |
| Frontend ESLint + `tsc` + Vitest (validation, peaks, YouTube parsing, recorder format choice, upload client with progress and errors, import components) | ✅ 47 passed |
| Frontend production build | ✅ pass |
| Playwright end-to-end in Chromium (`e2e/import.mjs`): pick file → local waveform and preview → upload creates project → sources listed → signed URL streams → record/pause/resume/stop with a fake microphone → save to existing project → YouTube lookup, metadata and embed → reference project → delete source → dashboard → mobile layout without overflow | ✅ 11 checks passed |
| Phase 1 end-to-end (`e2e/smoke.mjs`) | ✅ still passes |
| 32 MB WAV uploaded through the Next.js `/api` proxy | ✅ 201 in under 1 s (found and fixed a 10 MB proxy body limit) |
| Backend Docker image: migrations, register, upload with FFmpeg inside the container | ✅ pass (see notes) |
| `docker compose config` with `.env.example` | ✅ valid |

### Outstanding issues / notes
- **Sandbox limits during verification:** the build sandbox cannot reach Debian's package mirrors, Docker Hub's MinIO image or youtube.com. So the Docker image was verified with a static FFmpeg build substituted for the `apt-get install ffmpeg` line, MinIO was replaced by a moto S3 server in tests, and the YouTube metadata endpoint was stubbed in the browser test (the embed shows blank in screenshot `p2-04`). A new CI `docker` job builds both real images and runs `ffprobe` inside the backend image, so the `apt` line is checked on GitHub.
- Without `YOUTUBE_API_KEY`, YouTube durations are not shown (oEmbed does not provide them).
- The Next.js proxy accepts request bodies up to 110 MB. If `MAX_UPLOAD_BYTES` is raised above that, raise `proxyClientMaxBodySize` in `frontend/next.config.ts` too.
- Uploads are processed in the request (fast for files up to the 100 MB / 20 minute limits). Heavier processing moves to the Phase 3 worker queue.
- Recording on iOS Safari produces MP4/AAC; this is supported by the backend but has not been tested on a physical iPhone yet (planned with Phase 7 device testing).

## Next: Phase 3, AI Transcription Engine
Redis queue and workers, FFmpeg decode/normalise, tempo and key detection, optional source separation (Demucs), Basic Pitch note transcription to MIDI, chord detection, confidence scores, live progress, retry and job logs. Decision needed: run lyric transcription (Whisper) locally or via a hosted API.
