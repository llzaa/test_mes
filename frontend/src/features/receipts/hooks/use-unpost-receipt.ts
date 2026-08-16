import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiUnpostReceiptEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `POST /api/stock-receipts/{id}/unpost` — `posted → draft`.
 *
 * Universal post/unpost: soft-deletes lots the receipt created and returns
 * the document to DRAFT. If a downstream document touched the created lots
 * (consumption, merge), the backend returns 409 — user must unpost
 * downstream first.
 */
export function useUnpostReceipt(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiUnpostReceiptEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateReceipt(qc, stockReceiptId, projectId)
        toast.success(messages.receipts.toasts.unposted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
