import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiDeleteReceipt } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `DELETE /api/stock-receipts/{id}` — only valid while
 * the receipt is in `draft`. Backend returns 409 for posted receipts
 * (must unpost first).
 */
export function useDeleteReceipt(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiDeleteReceipt({
    mutation: {
      onSuccess: () => {
        invalidateReceipt(qc, stockReceiptId, projectId)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
