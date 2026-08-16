import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiDeleteLine } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Delete a line from a draft receipt.
 *
 * Backend: `DELETE /api/stock-receipts/{receipt_id}/lines/{line_id}`.
 * Allowed only while the receipt is in `draft` (the table hides the
 * delete button for posted/cancelled).
 */
export function useDeleteReceiptLine(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiDeleteLine({
    mutation: {
      onSuccess: () => {
        invalidateReceipt(qc, stockReceiptId, projectId)
        toast.success(messages.receipts.toasts.lineDeleted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
