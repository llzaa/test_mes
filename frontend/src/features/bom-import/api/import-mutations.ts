import {
  appsBomApiImportCommitImport,
  appsBomApiImportLinkProjectDrawings,
  appsBomApiImportPreviewImport,
  appsBomApiImportUploadDrawingFiles,
  getAppsBomApiListProjectsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { CommitOut } from '@/lib/api/generated/types.ts/commitOut'
import type { DrawingUploadOut } from '@/lib/api/generated/types.ts/drawingUploadOut'
import type { LinkDrawingsOut } from '@/lib/api/generated/types.ts/linkDrawingsOut'
import type { PreviewOut } from '@/lib/api/generated/types.ts/previewOut'
import { useMutation, useQueryClient } from '@tanstack/react-query'

export type ImportBody = {
  payload: Record<string, unknown>
  project_id?: number | null
}

// Orval types every endpoint as `{ data, status, headers }`, but our shared
// mutator resolves to the parsed body (see lib/api/fetcher.ts). The cast keeps
// call sites honest about what actually arrives at runtime.
const asBody = <T>(value: unknown) => value as T

/** Dry run: parse, reconcile and diff without writing anything. */
export function usePreviewImport() {
  return useMutation<PreviewOut, unknown, ImportBody>({
    mutationFn: async (body) => asBody<PreviewOut>(await appsBomApiImportPreviewImport(body)),
  })
}

/** Writes. Creates the project without `project_id`, extends it with one. */
export function useCommitImport() {
  const qc = useQueryClient()
  return useMutation<CommitOut, unknown, ImportBody>({
    mutationFn: async (body) => asBody<CommitOut>(await appsBomApiImportCommitImport(body)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: getAppsBomApiListProjectsQueryKey() })
    },
  })
}

export type { CommitOut, PreviewOut }

/** Attach PDF drawings to a project — one DrawingSheet per page. */
export function useUploadDrawings() {
  return useMutation<DrawingUploadOut, unknown, { projectId: number; files: File[] }>({
    mutationFn: async ({ projectId, files }) =>
      asBody<DrawingUploadOut>(await appsBomApiImportUploadDrawingFiles(projectId, { files })),
  })
}

/** Point parts and marks at the pages their import named. */
export function useLinkDrawings() {
  const qc = useQueryClient()
  return useMutation<LinkDrawingsOut, unknown, number>({
    mutationFn: async (projectId) =>
      asBody<LinkDrawingsOut>(await appsBomApiImportLinkProjectDrawings(projectId)),
    onSuccess: () => {
      qc.invalidateQueries()
    },
  })
}

export type { DrawingUploadOut, LinkDrawingsOut }
