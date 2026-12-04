import type { ProjectFilters } from "@/types/api";

export const queryKeys = {
  me: ["me"] as const,
  dashboard: ["dashboard"] as const,
  library: ["library"] as const,
  projects: (filters: ProjectFilters = {}) => ["projects", filters] as const,
  allProjects: ["projects"] as const,
  project: (id: string) => ["project", id] as const,
  preferences: ["preferences"] as const,
  instruments: ["instruments"] as const,
  transcriptions: (projectId: string) => ["transcriptions", projectId] as const,
  transcription: (id: string) => ["transcription", id] as const,
};
