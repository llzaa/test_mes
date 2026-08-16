import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiUpdateReceipt } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for the receipt header card's inline edits.
 *
 * Backend: `PUT /api/stock-receipts/{receipt_id}` with `StockReceiptUpdate`
 * (every field optional + nullable — title/document_number/notes only).
 * The header card commits a **single field** per blur, so the consumer
 * pre-shapes the `data` payload to one key.
 *
 * Editable only when `status === 'draft'`. Posted/cancelled receipts are
 * read-only — the card disables every InlineCell so this hook never fires
 * outside the draft window.
 */
export function useUpdateReceipt(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiUpdateReceipt({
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
