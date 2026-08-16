import {
  appsBomApiCreateProjectEndpoint,
  appsBomApiDeleteProjectEndpoint,
  appsBomApiUpdateProjectEndpoint,
  getAppsBomApiGetProjectQueryKey,
  getAppsBomApiListProjectsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { ProjectCreate } from '@/lib/api/generated/types.ts/projectCreate'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import type { ProjectUpdate } from '@/lib/api/generated/types.ts/projectUpdate'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Project CRUD mutation hooks. Mirror `global-mutations.ts` style: each hook
 * owns its cache invalidation, components own toast/dialog lifecycle.
 */

export function useCreateProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: ProjectCreate) => appsBomApiCreateProjectEndpoint(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: getAppsBomApiListProjectsQueryKey() })
    },
  })
}

export function useUpdateProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ projectId, payload }: { projectId: number; payload: ProjectUpdate }) =>
      appsBomApiUpdateProjectEndpoint(projectId, payload),
    onSuccess: (_data, { projectId }) => {
      qc.invalidateQueries({ queryKey: getAppsBomApiListProjectsQueryKey() })
      qc.invalidateQueries({ queryKey: getAppsBomApiGetProjectQueryKey(projectId) })
    },
  })
}

export function useDeleteProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (projectId: number) => appsBomApiDeleteProjectEndpoint(projectId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: getAppsBomApiListProjectsQueryKey() })
    },
  })
}

export type { ProjectCreate, ProjectSchema, ProjectUpdate }
