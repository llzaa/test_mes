import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiPostReceiptEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `POST /api/stock-receipts/{id}/post` — `draft → posted`.
 *
 * Backend creates a `StockLot` (or `MaterialStockItem`) per line and writes
 * an append-only `InventoryTransaction` (rule #13). Reversibility is
 * handled by the backend's `cancel` endpoint.
 *
 * Invalidates the receipt detail tree (so the header re-renders with
 * `posted_at`) plus the project's receipts list so the list view reflects
 * the status flip on next mount.
 *
 * Toasts on both branches; the surface above (`ReceiptHeaderCard`) only
 * owns the click — error reporting is centralized here so every call site
 * gets identical UX.
 */
export function usePostReceipt(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiPostReceiptEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateReceipt(qc, stockReceiptId, projectId)
        toast.success(messages.receipts.toasts.posted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
