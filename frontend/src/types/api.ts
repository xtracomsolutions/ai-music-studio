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
