"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardApi, instrumentsApi, libraryApi, projectsApi } from "@/services/api/projects";
import type { ProjectFilters, ProjectInput } from "@/types/api";
import { queryKeys } from "./queryKeys";

export function useDashboard() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: dashboardApi.get,
    // Keep the processing queue moving while transcriptions run.
    refetchInterval: (q) => (q.state.data?.processing_queue.length ? 3000 : false),
  });
}

export function useLibrary() {
  return useQuery({ queryKey: queryKeys.library, queryFn: libraryApi.get });
}

export function useProjectList(filters: ProjectFilters) {
  return useQuery({
    queryKey: queryKeys.projects(filters),
    queryFn: () => projectsApi.list(filters),
    placeholderData: keepPreviousData,
  });
}

export function useProject(id: string) {
  return useQuery({ queryKey: queryKeys.project(id), queryFn: () => projectsApi.get(id), enabled: !!id });
}

export function useInstruments() {
  return useQuery({ queryKey: queryKeys.instruments, queryFn: instrumentsApi.list, staleTime: Infinity });
}

/** Refresh every view that can show project data after a change. */
function useInvalidateProjects() {
  const qc = useQueryClient();
  return (projectId?: string) => {
    qc.invalidateQueries({ queryKey: queryKeys.allProjects });
    qc.invalidateQueries({ queryKey: queryKeys.dashboard });
    qc.invalidateQueries({ queryKey: queryKeys.library });
    if (projectId) qc.invalidateQueries({ queryKey: queryKeys.project(projectId) });
  };
}

export function useCreateProject() {
  const invalidate = useInvalidateProjects();
  return useMutation({
    mutationFn: (body: ProjectInput & { title: string }) => projectsApi.create(body),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateProject() {
  const qc = useQueryClient();
  const invalidate = useInvalidateProjects();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ProjectInput }) => projectsApi.update(id, body),
    onSuccess: (project) => {
      qc.setQueryData(queryKeys.project(project.id), project);
      invalidate(project.id);
    },
  });
}

export function useDeleteProject() {
  const qc = useQueryClient();
  const invalidate = useInvalidateProjects();
  return useMutation({
    mutationFn: (id: string) => projectsApi.remove(id),
    onSuccess: (_d, id) => {
      qc.removeQueries({ queryKey: queryKeys.project(id) });
      invalidate();
    },
  });
}

export function useDuplicateProject() {
  const invalidate = useInvalidateProjects();
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title?: string }) => projectsApi.duplicate(id, title),
    onSuccess: () => invalidate(),
  });
}

export function useFolderMutations() {
  const qc = useQueryClient();
  const refresh = () => {
    qc.invalidateQueries({ queryKey: queryKeys.library });
    qc.invalidateQueries({ queryKey: queryKeys.allProjects });
  };
  return {
    create: useMutation({ mutationFn: libraryApi.createFolder, onSuccess: refresh }),
    rename: useMutation({
      mutationFn: ({ id, name }: { id: string; name: string }) => libraryApi.updateFolder(id, { name }),
      onSuccess: refresh,
    }),
    remove: useMutation({ mutationFn: libraryApi.deleteFolder, onSuccess: refresh }),
  };
}
