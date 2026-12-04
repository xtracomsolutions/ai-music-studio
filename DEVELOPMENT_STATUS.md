# Development status

_Last updated: 2026-12-04_

| Phase | Status |
|---|---|
| 1. Foundation | ✅ Complete and tested |
| 2. Import Studio | ✅ Complete and tested |
| 3. AI Transcription Engine | ✅ Complete and tested (PR) |
| 4. Music Studio | ⏭ Next |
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

## Phase 3: AI Transcription Engine

### Implemented
- **Job queue and workers:** jobs live in `transcription_jobs` and are claimed by workers (`python -m app.worker`, a `worker` service in Docker Compose) with `SELECT ... FOR UPDATE SKIP LOCKED`. No extra broker. One active job per project (partial unique index). Heartbeats every 15 s; jobs from crashed workers are re-queued, then failed after `max_attempts`. Graceful stop on SIGTERM.
- **Pipeline (15 stages from the brief, each a separate module in `backend/app/pipeline/`):** validate (ffprobe) → decode and EBU R128 loudness-normalise to 22.05 kHz mono (FFmpeg) → harmonic/percussive source separation and spectral features (librosa HPSS, chunked for long files) → tempo, beats, 3/4 vs 4/4 and downbeats (librosa beat tracker + accent analysis) → polyphonic notes (Basic Pitch, ONNX) with overtone "ghost" removal → key (Krumhansl-Kessler on chroma + note histogram) → melody / bass / harmony split → chords (12 roots × 11 qualities: maj, min, 7, maj7, m7, sus2, sus4, dim, aug, m7b5, dim7; beat-synchronous chroma, bass-root weighting, Viterbi smoothing, slash chords from the bass line) → quantisation to the beat grid (follows tempo drift, 1/16 resolution) → MIDI (pretty_midi; reopened to verify) → MusicXML (music21: Melody, Harmony, Bass staves, key/time signature, tempo, chord symbols) → confidence → save.
- **Confidence:** per note, per chord, per track, and for key, tempo and metre, plus a weighted overall score. Shown everywhere results appear; low-confidence chords are outlined. Solo (monophonic) recordings get halved chord confidence and a log warning.
- **Retry without duplicates:** `POST /retry` re-queues the same job (attempt + 1). Unexpected errors retry automatically; errors about the audio fail at once with a readable message. Re-transcribing replaces only AI-generated tracks, chords and score (rows tagged with `job_id`), and deletes the previous run's files.
- **Cancel:** immediate for queued jobs; running jobs stop between stages and leave no partial data or files.
- **Live progress:** Server-Sent Events (`/api/transcriptions/{id}/progress`) with progress, stage and log events; the UI falls back to polling if the stream drops. Verified through the Next.js proxy.
- **Processing logs:** every stage writes a log line with its measurements and timing; errors include a short traceback in `details`.
- **API:** create, get (with logs), retry, cancel, history, SSE progress, MIDI/MusicXML download, and read-only analysis, tracks (with notes) and chords. See `docs/API.md`.
- **Lyrics (Whisper), optional and switchable:** one setting, `LYRICS_PROVIDER`, picks `local` (default: faster-whisper on the worker's CPU, no key, model downloaded once into a volume), `openai` (OpenAI's hosted Whisper API, audio compressed to 16 kHz mono MP3 first; needs `OPENAI_API_KEY`, which stays on the server) or `none`. The user opts in per job and must confirm they may store the lyrics (master prompt rule); the API refuses otherwise. Lines are saved to `lyrics` with their start beat and `source=whisper`; a new run replaces only Whisper lyrics, never lyrics the user typed. A lyrics failure is logged as a warning and never fails the music transcription.
- **UI:** an "AI transcription" card on the project overview: pick a source and start; live progress bar, stage checklist with timings, log and Cancel; on failure the error, log and Retry; on success key/tempo/time with confidence, confidence breakdown, chord progression, tracks with note counts, MIDI and MusicXML downloads and "Transcribe again" (with a confirm). When a lyric provider is configured: an "Also transcribe lyrics" option with a permission checkbox, and a lyrics panel (lines with beat positions) in the results. Dashboard processing queue refreshes while jobs run and shows readable stage names. Mobile layout checked.

### Database changes
- `0004_transcription_engine`: `transcription_jobs` gains `requested_by_id`, `max_attempts`, `cancel_requested`, `heartbeat_at`, `worker_id`, `stages` (JSONB), `result` (JSONB), `confidence`, and the one-active-job-per-project partial unique index. `musical_tracks`, `chord_progressions` and `sheet_music` gain `job_id` (FK, indexed) so generated content can be replaced safely; `musical_tracks.confidence`; `audio_analysis.time_signature_confidence`. Downgrade tested by the suite (down to base and up again).

### Tests performed and results
| Check | Result |
|---|---|
| Backend `ruff` + `ruff format --check` + `mypy --strict` | ✅ pass |
| Backend `pytest` (real PostgreSQL, real FFmpeg, real Basic Pitch) | ✅ 118 passed, 1 skipped locally (84 earlier + 34 new) |
| Lyrics: config endpoint, permission and provider checks, hosted provider end to end against a mocked OpenAI endpoint (request format, segment timing → beats), local provider, replacing Whisper lyrics while keeping typed ones, a lyrics failure leaving the job successful | ✅ pass |
| Lyrics with a real Whisper model (`tiny`) on synthesised speech (espeak-ng) | Runs in CI (`RUN_WHISPER_MODEL_TEST=1`); the sandbox cannot download model weights. See the PR checks |
| Pipeline on synthesised songs with known content (`tests/synth.py`): 112 BPM 4/4 pop in C (C G Am F C G F C) and 96 BPM 3/4 waltz in F | ✅ tempo within 2 BPM, metre, key, 8/8 and ≥10/12 chords correct, ≥70% melody and ≥80% bass notes exact |
| MIDI reopened with pretty_midi (note count, tempo, durations); MusicXML re-parsed with music21 (key, time signature, chord symbols, measures) | ✅ pass |
| Jobs: full run, SSE stream during a live run, one-active-job rule, YouTube/no-audio validation, other users get 404, cancel queued + retry reusing the job, cancel while running (no partial data), undecodable audio fails with a message then succeeds on retry, unexpected error auto-retried, stale worker recovery, re-transcription replaces content and old files | ✅ pass |
| Frontend ESLint + `tsc` + Vitest | ✅ 56 passed (9 new: progress reducer, start, lyrics opt-in and permission, live SSE updates, results with lyrics, retry) |
| Frontend production build | ✅ pass |
| Playwright end-to-end (`e2e/transcribe.mjs`) against API + worker + Next.js with a real 61 s recording: upload → Transcribe → live progress over SSE through the proxy (0→2→8→30→75%) → results (129 BPM, E/Am/E7 progression) → MIDI and MusicXML download and validate → log → dashboard queue empties → mobile layout without overflow, no page errors | ✅ 9 checks passed |
| Real recordings (librosa sample set + a Basic Pitch test vocal): Tchaikovsky "Sugar Plum Fairy" → E minor (correct), Brahms Hungarian Dance 5 → G minor (the orchestral version's key), ragtime, jazz vamp, solo trumpet, solo voice | ✅ all complete; results plausible, chord confidence honestly low on dense mixes |
| 20-minute stress file (the maximum upload length) | ✅ finished in 3 min 14 s on CPU, peak memory 1.55 GB; 9,809 notes, 544-measure MusicXML |

### Outstanding issues / notes
- **Lyrics:** Whisper hears words, not sections; lines are not yet assigned to verse/chorus (Phase 4 editor). Accuracy drops on dense mixes because there is no vocal isolation (see Demucs below). The local `small` model needs about 1 GB RAM and adds roughly real-time-to-2× processing on CPU; set `WHISPER_MODEL=base` or `tiny` for speed, or switch to `openai`.
- **Demucs source separation** is not included: it needs PyTorch (~1 GB image growth, slow on CPU). HPSS is used instead. It can be added as an optional worker image later.
- Chord recognition is template-based. It is reliable on clear harmony and weaker on dense mixes, jazz voicings and solo lines; confidence reflects this, and the Phase 5 chord editor is the correction path. Triplets and swing are quantised to sixteenths.
- Only 3/4 and 4/4 are detected; 6/8 and other metres are left to manual correction (Phase 4/5).
- The Docker image now includes the audio/ML libraries. The sandbox can't reach Debian mirrors, so the image build is checked by the CI `docker` job, which also loads the Basic Pitch model inside the image.
- Basic Pitch 0.4 pins TensorFlow, which has no Python 3.13 wheels; `pyproject.toml` overrides that dependency and runs the bundled ONNX model instead (same model weights).

## Next: Phase 4, Music Studio
Sheet music rendering (OpenSheetMusicDisplay from the generated MusicXML), interactive piano roll on the shared note representation, Tone.js playback, track management and note editing.
