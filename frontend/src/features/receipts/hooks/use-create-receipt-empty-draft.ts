import { appsInventoryApiCreateReceiptEmptyDraft } from '@/lib/api/generated/endpoints'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Mutation wrapper for `POST /api/stock-receipts/drafts/` — empty body.
 * Used by the global SR list «Створити» button to spawn an empty draft and
 * land the user on the per-id editor (matches mockup `SrList.onCreate`).
 */
export function useCreateReceiptEmptyDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsInventoryApiCreateReceiptEmptyDraft(),
    onSuccess: () => {
      // Invalidate all global stock-receipts lists (covers all project filters).
      qc.invalidateQueries({ queryKey: ['/api/stock-receipts'], exact: false })
      qc.invalidateQueries({ queryKey: ['stock-receipts'] })
      qc.invalidateQueries({ queryKey: ['inventory'] })
    },
  })
}
