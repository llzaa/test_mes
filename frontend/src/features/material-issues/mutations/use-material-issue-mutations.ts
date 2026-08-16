import {
  appsWorkordersApiCreateMaterialIssueEmptyDraft,
  appsWorkordersApiDeleteMaterialIssueGlobal,
  appsWorkordersApiPostMaterialIssueGlobal,
  appsWorkordersApiUnpostMaterialIssueGlobal,
  appsWorkordersApiUpdateMaterialIssueGlobal,
  getAppsWorkordersApiGetMaterialIssueGlobalQueryKey,
  getAppsWorkordersApiListMaterialIssuesGlobalQueryKey,
} from '@/lib/api/generated/endpoints'
import type { MaterialIssueUpdateIn } from '@/lib/api/generated/types.ts/materialIssueUpdateIn'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Mutations for the global MIN editor (Phase 13 / ADR-0003 Iter 2 mockup parity).
 *
 * Backend endpoints (global, not WO-nested):
 *  - `POST /api/material-issues/drafts/`    → create empty draft (storekeeper=current_user, today, etc.)
 *  - `PATCH /api/material-issues/{id}/`     → update_draft (sentinel for project/WO/recipient)
 *  - `POST /api/material-issues/{id}/post/` → DRAFT → POSTED (validates project/recipient/lines)
 *  - `POST /api/material-issues/{id}/unpost/`
 *  - `DELETE /api/material-issues/{id}/`
 */

function invalidateMin(qc: ReturnType<typeof useQueryClient>, materialIssueId?: number) {
  qc.invalidateQueries({
    queryKey: getAppsWorkordersApiListMaterialIssuesGlobalQueryKey(),
    exact: false,
  })
  if (materialIssueId !== undefined) {
    qc.invalidateQueries({
      queryKey: getAppsWorkordersApiGetMaterialIssueGlobalQueryKey(materialIssueId),
    })
  }
  qc.invalidateQueries({ queryKey: ['phase12', 'material-issues'] })
  qc.invalidateQueries({ queryKey: ['inventory'] })
}

export function useCreateMaterialIssueEmptyDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsWorkordersApiCreateMaterialIssueEmptyDraft(),
    onSuccess: () => invalidateMin(qc),
  })
}

export function useUpdateMaterialIssue() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      materialIssueId,
      data,
    }: { materialIssueId: number; data: MaterialIssueUpdateIn }) =>
      appsWorkordersApiUpdateMaterialIssueGlobal(materialIssueId, data),
    onSuccess: (_data, vars) => invalidateMin(qc, vars.materialIssueId),
  })
}

export function usePostMaterialIssue() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ materialIssueId }: { materialIssueId: number }) =>
      appsWorkordersApiPostMaterialIssueGlobal(materialIssueId),
    onSuccess: (_data, vars) => invalidateMin(qc, vars.materialIssueId),
  })
}

export function useUnpostMaterialIssue() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ materialIssueId }: { materialIssueId: number }) =>
      appsWorkordersApiUnpostMaterialIssueGlobal(materialIssueId),
    onSuccess: (_data, vars) => invalidateMin(qc, vars.materialIssueId),
  })
}

export function useDeleteMaterialIssue() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ materialIssueId }: { materialIssueId: number }) =>
      appsWorkordersApiDeleteMaterialIssueGlobal(materialIssueId),
    onSuccess: () => invalidateMin(qc),
  })
}
