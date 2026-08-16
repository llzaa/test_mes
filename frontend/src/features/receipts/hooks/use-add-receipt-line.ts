import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiAddLine } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Add a line to a draft receipt.
 *
 * Backend: `POST /api/stock-receipts/{receipt_id}/lines` with
 * `StockReceiptLineCreate`. Editable only while the receipt is in `draft`
 * — the table hides the "Додати рядок" button for posted/cancelled.
 */
export function useAddReceiptLine(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiAddLine({
    mutation: {
      onSuccess: () => {
        invalidateReceipt(qc, stockReceiptId, projectId)
        toast.success(messages.receipts.toasts.lineAdded)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
