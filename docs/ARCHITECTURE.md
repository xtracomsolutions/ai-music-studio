# AI Music Studio: Architecture & Plan

This document covers the five "before coding" items from the master prompt: requirements
analysis, architecture and repository structure, technical dependencies, external services that
need API keys, the database schema, and the phase-by-phase checklist.

## 1. Requirements analysis

AI Music Studio turns audio a user is authorised to use into editable, playable music: sheet
music, lead sheets, chord charts, a piano roll, MIDI and MusicXML. The key design consequences:

| Requirement | Consequence for the design |
|---|---|
| Transcription is slow (seconds to minutes) and CPU/GPU heavy | Separate **worker** processes and a **job queue**; the API never transcribes inline. Progress via SSE. |
| Each pipeline stage is a separate service, retryable without duplicating projects | Jobs belong to a project; a retry increments `attempt` on the same job row; each stage writes `processing_logs`. |
| Piano roll and sheet music must stay in sync | One **shared internal representation** (tracks → notes in *beats*, chords, sections) in Postgres. MusicXML/MIDI are *derived* from it, never edited directly. |
| Large audio and export files | Stored in **S3-compatible object storage**, referenced by `storage_key`; downloads via signed URLs. |
| Multi-user SaaS with data isolation | Every query is scoped by `owner_id`; cross-user access returns 404 (not 403) so ids are not disclosed. |
| Mobile-first, PWA, later Capacitor | Next.js App Router, responsive layouts, bottom navigation on phones; device APIs behind an abstraction layer (Phase 7). |
| AI output is an estimate | Confidence values on analysis, notes and chords; everything stays user-editable. |
| Copyright | No YouTube audio extraction or DRM bypass. YouTube is metadata + embed only; transcription needs an uploaded, rights-confirmed copy. Lyrics stored only when permitted; source audio has a retention setting. |

## 2. Architecture

```
            Browser / PWA / (later) Capacitor app
                          │  same-origin HTTPS
                          ▼
   ┌─────────────────────────────────────────────┐
   │ Next.js 16 (App Router)                     │  UI, route guard (proxy.ts),
   │  /api/* ──rewrite──►                        │  /api/* proxied to FastAPI
   └─────────────────────────────────────────────┘
                          │
                          ▼
   ┌─────────────────────────────────────────────┐       ┌──────────────┐
   │ FastAPI                                     │──────►│ PostgreSQL 16│
   │  auth · projects · library · dashboard      │       └──────────────┘
   │  (P2) import  (P3) transcription  (P5) ...  │       ┌──────────────┐
   └─────────────────────────────────────────────┘──────►│ Object store │ (P2: MinIO/S3)
                          │ enqueue                       └──────────────┘
                          ▼
   ┌─────────────────────────────────────────────┐
   │ Workers (P3): FFmpeg · librosa · Basic Pitch│  claim jobs from PostgreSQL
   │ (ONNX) · music21 · pretty_midi              │  (FOR UPDATE SKIP LOCKED)
   └─────────────────────────────────────────────┘
```

Built in Phase 1: Next.js, FastAPI, PostgreSQL, Docker Compose. Phase 2 added object storage
(MinIO in Docker, any S3-compatible store in production, or a local folder for development) and
FFmpeg in the backend image. Phase 3 added transcription workers (same image,
`python -m app.worker`); the job queue is a PostgreSQL table rather than Redis (see below).

**Transcription (Phase 3).** `POST /api/transcriptions` inserts a `transcription_jobs` row in the
request's transaction. Workers claim the oldest queued job with `SELECT ... FOR UPDATE SKIP
LOCKED`, so any number of workers can run without a broker and no job is lost: a background
thread refreshes `heartbeat_at`, and a job whose worker goes silent for
`WORKER_STALE_AFTER_SECONDS` is re-queued (or failed after `max_attempts`). A partial unique index
allows one active job per project. Each pipeline stage is its own module in
`backend/app/pipeline/` (decode, spectral, rhythm, tonality, notes, chords, quantize, midi,
notation, confidence) with plain inputs and outputs; `runner.py` chains them, commits stage
status and log lines as they happen, checks for cancellation between stages, and writes all
results in one final transaction (tracks + notes, chords, analysis, sheet music, project key /
tempo / time signature). MIDI and MusicXML go to object storage under
`users/{user}/projects/{project}/transcriptions/{job}/`. The API streams progress to the browser
as Server-Sent Events by polling the job row (`PROGRESS_POLL_SECONDS`), which works through the
Next.js proxy and any HTTP load balancer. Basic Pitch runs from its bundled ONNX model with
onnxruntime: TensorFlow is not installed (it has no Python 3.13 wheels and adds ~500 MB).

**Imports (Phase 2).** Uploads and recordings are streamed to a temp file with a size limit,
checked by content with `ffprobe` (never by file name), decoded once with `ffmpeg` to get waveform
peaks and a reliable duration (browser recordings often have no duration header), checked against
the user's storage quota, then stored under `users/{user}/projects/{project}/sources/{id}.{ext}`.
Audio is never served from a public bucket: the browser asks for a signed URL
(`/api/media/{id}?exp&sig`, HMAC, 15 minutes) and the API streams it with Range support. Sources
get a `retain_until` date from the user's audio-retention preference; a cleanup task (run hourly
inside the API, or `python -m app.tasks.cleanup`) deletes expired audio, audio of projects deleted
more than 30 days ago, and stale temp files. YouTube links store metadata and play through the
privacy-enhanced embed (`youtube-nocookie.com`); no audio is extracted.

**Auth.** Argon2id password hashes. Login issues a JWT (HS256) whose session id is recorded in
`auth_sessions`, so logout really revokes it server-side. Browsers receive it as an HttpOnly,
SameSite=Lax cookie; API clients (and the future mobile app) can use `Authorization: Bearer`.

## 3. Repository structure

```
ai-music-studio/
├── backend/                     FastAPI service
│   ├── app/
│   │   ├── api/routes/          auth, users, projects, library(+dashboard), health
│   │   ├── api/deps.py          DB session, current user, rate-limit dependencies
│   │   ├── core/                config, security (hashing/JWT), errors, rate limiting
│   │   ├── db/                  declarative base, mixins, session
│   │   ├── models/              SQLAlchemy models (20 tables)
│   │   ├── schemas/             Pydantic request/response models + validation
│   │   ├── services/            business logic (auth, projects, dashboard)
│   │   └── main.py              app factory
│   ├── alembic/versions/        0001 schema, 0002 instrument seed
│   └── tests/                   pytest against real PostgreSQL
├── frontend/                    Next.js 16 app
│   ├── src/app/                 (auth)/login, (auth)/register, (studio)/dashboard, library,
│   │                            settings, projects/[projectId]/{overview,sheet-music,
│   │                            piano-roll,chords,export}
│   ├── src/components/          shared, layout, dashboard, library, project, settings
│   ├── src/services/api/        typed API client (no business logic in components)
│   ├── src/hooks/               React Query hooks
│   ├── src/types/ src/utils/
│   ├── src/proxy.ts             signed-out route guard
│   └── e2e/smoke.mjs            Playwright end-to-end run
├── docs/                        architecture, API reference, screenshots
├── docker-compose.yml  .env.example
├── README.md  DEVELOPMENT_STATUS.md
```

Phase 2 added `app/(studio)/import`, `components/{audio-import,audio-player}`, `services/audio`,
`hooks/useRecorder`, and on the backend `services/{storage,audio,imports,youtube}`, `api/routes/imports`
and `tasks/cleanup`. Later phases add `components/{notation,piano-roll,chord-editor,transpose,export}`,
`services/{music,playback}`, `pricing`, `admin`, and `backend/app/workers/`.

## 4. Technical dependencies

| Layer | Installed (Phases 1–2) | Later phases |
|---|---|---|
| Frontend | Next.js 16.5, React 19.3, TypeScript 5, Tailwind CSS 4, TanStack Query 5, lucide-react | OpenSheetMusicDisplay (P4), Tone.js (P4), Workbox/serwist (P7), Capacitor (P7) |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pydantic 2, pwdlib[argon2], PyJWT; boto3, httpx, python-multipart (P2) | redis + RQ/Arq (P3), librosa, Basic Pitch, Demucs, music21, pretty_midi (P3), ReportLab or MuseScore CLI for PDF (P6) |
| System | PostgreSQL 16; FFmpeg, MinIO/S3 (P2) | Redis (P3), FluidSynth + a permissively licensed SoundFont for audio rendering (P6) |
| Tooling | pytest, ruff, mypy (strict), ESLint, Vitest, Testing Library, Playwright | |

## 5. External services that need API keys

None are required to run Phases 1–2. A YouTube Data API key is optional (without it, oEmbed supplies title, channel and thumbnail, but not duration).

| Service | Phase | Needed for | Notes |
|---|---|---|---|
| **YouTube Data API v3** (Google Cloud) | 2 | Title, thumbnail, duration, channel | Free quota. Metadata and embed only: no audio download. |
| **S3-compatible storage** (AWS S3, Cloudflare R2, or self-hosted MinIO) | 2 | Audio and exports | MinIO in Docker for development needs no external account. |
| Whisper | 3 (optional) | Lyric transcription | Switchable with `LYRICS_PROVIDER`: local faster-whisper (default, no key) or OpenAI's hosted API (key on the server only). Opt-in per job with a lyrics permission. |
| Payments (e.g. Stripe) | 8 | Subscriptions | Tables are ready (`subscriptions`); not built until commercial launch. |
| Error monitoring (e.g. Sentry) | 8 | Production error tracking | Optional. |

Basic Pitch, Demucs, librosa and music21 are open-source and run locally: no keys.

## 6. Database schema (Phase 1, migration `0001`)

UUID primary keys, `created_at`/`updated_at` timestamps, soft delete (`deleted_at`) where
users can delete things, enum-like columns stored as VARCHAR + CHECK constraint.

| Table | Purpose | Key columns / constraints |
|---|---|---|
| `users` | Accounts | `email` unique (lower-cased), `password_hash` (Argon2id), `is_active`, `is_admin`, soft delete |
| `user_profiles` | Display info | 1:1 user; `display_name`, `primary_instrument` |
| `user_preferences` | Studio settings | 1:1 user; chord notation (letter/solfège/Nashville), enharmonic preference, theme, paper size, default instrument, source-audio retention days |
| `subscriptions` | Plan & quota | 1:1 user; plan, status, `storage_quota_bytes` |
| `auth_sessions` | Revocable sessions | token session id, `expires_at`, `revoked_at` |
| `library_folders` | Library organisation | owner, nested via `parent_id` (cycle-checked), soft delete |
| `projects` | A song | owner, folder, title, artist, status, key, tempo (CHECK 0–400), time signature, favourite, `duplicated_from_id`, `last_opened_at`, soft delete; indexes on (owner, updated_at), (owner, favourite), (owner, key) |
| `source_media` | Audio sources | project; kind upload/youtube/recording, size, duration, `storage_key`, `rights_confirmed`, `retain_until` |
| `transcription_jobs` | Pipeline runs | project, source; status, `current_stage`, progress (CHECK 0–100), `attempt`, error |
| `processing_logs` | Per-stage logs | job, stage, level, message, details |
| `audio_analysis` | Analysis results | tempo/key/time signature with confidences, beat times, features |
| `instruments` | Playback catalogue | seeded by `0002`: grand piano, electric piano, acoustic/electric guitar, bass, strings, synthesiser (GM programs) |
| `musical_tracks` | Shared representation | project, instrument, role, volume, pan, mute/solo, clef |
| `musical_notes` | Shared representation | track; MIDI pitch (CHECK 0–127), `start_beat`, `duration_beats` (>0), velocity (1–127), confidence |
| `song_sections` | Intro/verse/chorus… | type, name, start/end beat, repeat count, position |
| `chord_progressions` | Chord events | symbol, root, quality, bass, confidence, `is_user_edited`, optional section |
| `lyrics` | Lyrics | text, timing, source (user/whisper), `is_permitted` |
| `sheet_music` | Rendered notation | MusicXML `storage_key` + checksum, layout |
| `project_versions` | Version history | unique (project, version_number), JSONB snapshot |
| `exported_files` | Exports | format, status, `storage_key`, size, settings |

Relationships required by the brief (user → projects, project → sources, jobs, tracks, versions,
exports; track → notes) are all foreign keys with `ON DELETE CASCADE` from the parent.

## 7. Phase checklist

- [x] **Phase 1, Foundation:** repo, FastAPI, PostgreSQL + migrations, auth, dark UI, dashboard, project library, Docker
- [x] **Phase 2, Import Studio:** object storage, upload (MP3/WAV/M4A/FLAC/OGG) with size/format validation and progress, microphone recording, waveform preview, duration detection, YouTube metadata + embed, rights confirmation
- [x] **Phase 3, AI Transcription Engine:** PostgreSQL job queue + workers, FFmpeg decode/normalise, HPSS separation, tempo/beats/metre and key (librosa), Basic Pitch → notes → melody/bass/harmony, chord detection (chroma + Viterbi), quantisation, MIDI (pretty_midi), MusicXML (music21), confidence, SSE progress, retry, cancel, logs. optional Whisper lyrics (local or hosted). Deferred: Demucs
- [ ] **Phase 4, Music Studio:** OSMD sheet music, piano roll editor, Tone.js playback, tracks, note editing, shared-representation sync
- [ ] **Phase 5, Chords & Transposition:** chord editor, lead sheets, sections, transposition engine with enharmonic spelling, undo/redo
- [ ] **Phase 6, Export:** PDF score/lead sheet/chord chart, MIDI, MusicXML, MP3/WAV rendering, export management
- [ ] **Phase 7, PWA & Mobile:** manifest, service worker, offline library, install prompt, Capacitor preparation
- [ ] **Phase 8, Production:** security audit, Redis-backed rate limits, performance tests, deployment, backups, monitoring, user guide
