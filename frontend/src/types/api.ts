// Types mirror the FastAPI response schemas (see backend/app/schemas).

export type ProjectStatus = "draft" | "importing" | "processing" | "ready" | "failed";
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type ChordNotation = "letter" | "solfege" | "nashville";
export type EnharmonicPreference = "auto" | "sharps" | "flats";
export type Theme = "dark" | "light" | "system";
export type PaperSize = "a4" | "letter";
export type ProjectSort = "updated" | "created" | "title" | "opened";

export interface Profile {
  display_name: string;
  avatar_url: string | null;
  bio: string | null;
  primary_instrument: string | null;
}

export interface User {
  id: string;
  email: string;
  is_admin: boolean;
  created_at: string;
  profile: Profile;
  plan: "free" | "pro" | "team";
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: string;
  expires_at: string;
}

export interface Project {
  id: string;
  title: string;
  artist: string | null;
  description: string | null;
  status: ProjectStatus;
  folder_id: string | null;
  duplicated_from_id: string | null;
  musical_key: string | null;
  tempo_bpm: number | null;
  time_signature: string | null;
  primary_instrument: string | null;
  is_favourite: boolean;
  last_opened_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail extends Project {
  source_count: number;
  track_count: number;
  version_count: number;
  export_count: number;
}

export interface ProjectInput {
  title?: string;
  artist?: string | null;
  description?: string | null;
  folder_id?: string | null;
  musical_key?: string | null;
  tempo_bpm?: number | null;
  time_signature?: string | null;
  primary_instrument?: string | null;
  is_favourite?: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Folder {
  id: string;
  name: string;
  parent_id: string | null;
  color: string | null;
  project_count: number;
  created_at: string;
}

export interface Library {
  folders: Folder[];
  facets: { keys: string[]; instruments: string[] };
  total_projects: number;
  favourite_count: number;
}

export interface JobSummary {
  id: string;
  project_id: string;
  project_title: string;
  status: JobStatus;
  current_stage: string | null;
  progress: number;
  created_at: string;
}

export interface SourceSummary {
  id: string;
  project_id: string;
  project_title: string;
  kind: string;
  original_filename: string | null;
  duration_seconds: number | null;
  created_at: string;
}

export interface SheetSummary {
  id: string;
  project_id: string;
  project_title: string;
  title: string;
  kind: string;
  updated_at: string;
}

export interface StorageUsage {
  used_bytes: number;
  quota_bytes: number;
  source_bytes: number;
  export_bytes: number;
}

export interface Dashboard {
  stats: {
    total_projects: number;
    favourite_count: number;
    ready_count: number;
    processing_count: number;
  };
  recent_projects: Project[];
  favourites: Project[];
  processing_queue: JobSummary[];
  recent_imports: SourceSummary[];
  saved_sheet_music: SheetSummary[];
  storage: StorageUsage;
}

export interface Preferences {
  chord_notation: ChordNotation;
  enharmonic_preference: EnharmonicPreference;
  theme: Theme;
  paper_size: PaperSize;
  default_instrument_id: string | null;
  source_audio_retention_days: number | null;
}

export interface Instrument {
  id: string;
  slug: string;
  name: string;
  family: string;
  gm_program: number | null;
}

export interface ProjectFilters {
  q?: string;
  favourite?: boolean;
  key?: string;
  instrument?: string;
  folder_id?: string;
  unfiled?: boolean;
  created_from?: string;
  created_to?: string;
  sort?: ProjectSort;
  page?: number;
  page_size?: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: unknown };
}

export type SourceKind = "upload" | "youtube" | "recording";

export interface YouTubeMetadata {
  video_id: string;
  url: string;
  title: string;
  channel: string | null;
  thumbnail_url: string | null;
  duration_seconds: number | null;
  embeddable: boolean;
  source: "data_api" | "oembed";
}

export interface Source {
  id: string;
  project_id: string;
  kind: SourceKind;
  original_filename: string | null;
  mime_type: string | null;
  container_format: string | null;
  codec: string | null;
  size_bytes: number;
  duration_seconds: number | null;
  sample_rate: number | null;
  channels: number | null;
  youtube_video_id: string | null;
  external_metadata: (Partial<YouTubeMetadata> & Record<string, unknown>) | null;
  waveform_peaks: number[] | null;
  rights_confirmed: boolean;
  retain_until: string | null;
  created_at: string;
}

export interface ImportResult {
  project: ProjectDetail;
  source: Source;
}

export interface ImportLimits {
  max_upload_bytes: number;
  max_audio_duration_seconds: number;
  accepted_extensions: string[];
  youtube_metadata_source: "data_api" | "oembed";
}

// ---- Transcription (Phase 3) -----------------------------------------------------------

export type StageStatus = "pending" | "running" | "done" | "failed";
export type LogLevel = "debug" | "info" | "warning" | "error";
export type TrackRole = "melody" | "bass" | "harmony" | "drums" | "vocals" | "other";

export interface TranscriptionStage {
  key: string;
  label: string;
  status: StageStatus;
  started_at?: string | null;
  finished_at?: string | null;
  seconds?: number | null;
}

export interface ConfidenceBreakdown {
  notes: number;
  chords: number;
  key: number;
  tempo: number;
  metre: number;
  overall: number;
}

export interface TranscriptionResult {
  artifacts?: { midi?: string; musicxml?: string };
  confidence?: ConfidenceBreakdown;
  counts?: { notes: number; chords: number; measures: number; beats: number };
  key?: string;
  tempo_bpm?: number;
  time_signature?: string;
  replaced_by?: string;
  lyrics?: { provider?: string; model?: string; language?: string | null; lines?: number; error?: string } | null;
}

export interface Transcription {
  id: string;
  project_id: string;
  source_media_id: string | null;
  status: JobStatus;
  current_stage: string | null;
  progress: number;
  attempt: number;
  max_attempts: number;
  cancel_requested: boolean;
  error_message: string | null;
  stages: TranscriptionStage[] | null;
  result: TranscriptionResult | null;
  confidence: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ProcessingLog {
  id: string;
  stage: string;
  level: LogLevel;
  message: string;
  details: Record<string, unknown> | null;
  created_at: string;
}

export type LyricsProvider = "local" | "openai" | "none";

export interface TranscriptionConfig {
  lyrics_provider: LyricsProvider;
  lyrics_available: boolean;
  lyrics_unavailable_reason: string | null;
  whisper_model: string | null;
}

export interface Lyric {
  id: string;
  text: string;
  start_beat: number | null;
  language: string | null;
  source: string;
  section_id: string | null;
}

export interface TranscriptionOptions {
  sourceId?: string | null;
  lyrics?: boolean;
  lyricsPermitted?: boolean;
}

export interface TranscriptionDetail extends Transcription {
  logs: ProcessingLog[];
}

export interface AudioAnalysis {
  id: string;
  job_id: string | null;
  duration_seconds: number | null;
  tempo_bpm: number | null;
  tempo_confidence: number | null;
  musical_key: string | null;
  key_confidence: number | null;
  time_signature: string | null;
  time_signature_confidence: number | null;
  loudness_lufs: number | null;
  overall_confidence: number | null;
  beat_times: number[] | null;
  features: Record<string, unknown> | null;
  created_at: string;
}

export interface MusicalNote {
  id: string;
  pitch: number;
  start_beat: number;
  duration_beats: number;
  velocity: number;
  confidence: number | null;
  spelling: string | null;
}

export interface MusicalTrack {
  id: string;
  name: string;
  role: TrackRole;
  position: number;
  midi_channel: number;
  clef: string | null;
  volume: number;
  pan: number;
  is_muted: boolean;
  is_solo: boolean;
  instrument_id: string | null;
  job_id: string | null;
  confidence: number | null;
  notes: MusicalNote[];
}

export interface Chord {
  id: string;
  start_beat: number;
  duration_beats: number;
  symbol: string;
  root: string;
  quality: string;
  bass: string | null;
  confidence: number | null;
  is_user_edited: boolean;
  section_id: string | null;
}
