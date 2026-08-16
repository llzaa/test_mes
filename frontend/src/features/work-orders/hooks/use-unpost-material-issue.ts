import { customFetch } from '@/lib/api/fetcher'
import type { MaterialIssueOut } from '@/lib/api/generated/types.ts/materialIssueOut'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Розпровести Накладну на видачу: POSTED → DRAFT.
 *
 * Backend (ADR-0005 — global URL): `POST /api/material-issues/{note_id}/unpost/` → 200
 *
 * Сервіс реверсує stock-ефекти напряму на лотах/items (re-credit / re-status),
 * флипає `note.status = DRAFT`. `projectId` / `workOrderId` параметри
 * лишаються у сигнатурі hook-а лише для cache-invalidate ключів.
 */
export function useUnpostMaterialIssue(projectId: number, workOrderId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (materialIssueId: number) =>
      customFetch<MaterialIssueOut>(`/api/material-issues/${materialIssueId}/unpost/`, {
        method: 'POST',
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['phase12', 'material-issues', projectId, workOrderId] })
      qc.invalidateQueries({ queryKey: ['phase12', 'wip', projectId, workOrderId] })
      qc.invalidateQueries({ queryKey: ['storekeeping'] })
      qc.invalidateQueries({ queryKey: ['work-orders'] })
    },
  })
}
