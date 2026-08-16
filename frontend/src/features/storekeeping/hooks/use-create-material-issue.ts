import { customFetch } from '@/lib/api/fetcher'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { MaterialIssueCreateIn, MaterialIssueOut } from '../types'

/**
 * Storekeeper creates and posts a `Накладна на видачу` in one click.
 *
 * Backend contract (ADR-0005 — global URLs only):
 *   1. `POST /api/material-issues/drafts/`        → empty draft
 *   2. `PATCH /api/material-issues/{id}/`         → fill (project, WO, lines)
 *   3. `POST /api/material-issues/{id}/post/`     → post (stock-decrement)
 *
 * The three calls are not transactional from the client side — if step 3
 * fails, an orphan DRAFT remains visible in the global «Видачі» list and can
 * be resumed or deleted. This matches the universal draft → posted lifecycle
 * pattern (AGENTS.md §11).
 */
export function useCreateMaterialIssue(projectId: number, workOrderId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (data: MaterialIssueCreateIn) => {
      const draft = await customFetch<MaterialIssueOut>('/api/material-issues/drafts/', {
        method: 'POST',
      })
      await customFetch<MaterialIssueOut>(`/api/material-issues/${draft.id}/`, {
        method: 'PATCH',
        body: JSON.stringify({
          project_id: projectId,
          work_order_id: workOrderId,
          issue_date: data.issue_date,
          recipient_id: data.recipient_id,
          lines: data.lines,
          notes: data.notes,
        }),
      })
      return customFetch<MaterialIssueOut>(`/api/material-issues/${draft.id}/post/`, {
        method: 'POST',
      })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['storekeeping'] })
      qc.invalidateQueries({ queryKey: ['reservations'] })
      qc.invalidateQueries({ queryKey: ['work-orders'] })
      qc.invalidateQueries({ queryKey: ['phase12', 'material-issues', projectId, workOrderId] })
    },
  })
}
