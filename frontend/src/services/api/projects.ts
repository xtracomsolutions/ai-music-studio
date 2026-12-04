import type {
  Dashboard,
  Folder,
  Instrument,
  Library,
  Page,
  Project,
  ProjectDetail,
  ProjectFilters,
  ProjectInput,
} from "@/types/api";
import { request } from "./client";

export const projectsApi = {
  list: (filters: ProjectFilters = {}) =>
    request<Page<Project>>("/projects", { query: { ...filters } }),
  get: (id: string) => request<ProjectDetail>(`/projects/${id}`),
  create: (body: ProjectInput & { title: string }) =>
    request<ProjectDetail>("/projects", { method: "POST", body }),
  update: (id: string, body: ProjectInput) =>
    request<ProjectDetail>(`/projects/${id}`, { method: "PATCH", body }),
  remove: (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  open: (id: string) => request<ProjectDetail>(`/projects/${id}/open`, { method: "POST" }),
  duplicate: (id: string, title?: string) =>
    request<ProjectDetail>(`/projects/${id}/duplicate`, { method: "POST", body: title ? { title } : {} }),
  bundle: (id: string) => request<Record<string, unknown>>(`/projects/${id}/bundle`),
};

export const libraryApi = {
  get: () => request<Library>("/library"),
  createFolder: (body: { name: string; parent_id?: string | null; color?: string | null }) =>
    request<Folder>("/library/folders", { method: "POST", body }),
  updateFolder: (id: string, body: { name?: string; parent_id?: string | null; color?: string | null }) =>
    request<Folder>(`/library/folders/${id}`, { method: "PATCH", body }),
  deleteFolder: (id: string) => request<void>(`/library/folders/${id}`, { method: "DELETE" }),
};

export const dashboardApi = {
  get: () => request<Dashboard>("/dashboard"),
};

export const instrumentsApi = {
  list: () => request<Instrument[]>("/instruments"),
};
