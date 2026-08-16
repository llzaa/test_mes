import { invalidateReceipt } from '@/features/receipts/utils/invalidate-receipt'
import { formatApiError } from '@/lib/api/error'
import { useAppsInventoryApiUpdateLine } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Inline-edit hook for a receipt line's mutable fields.
 *
 * Backend: `PUT /api/stock-receipts/{receipt_id}/lines/{line_id}` with
 * `StockReceiptLineUpdate` (subset: `quantity?`, `length_mm?`,
 * `weight_kg?`, `notes?`). `material_id` / `part_id` / `assembly_id` are
 * NOT mutable — to swap the catalog target, delete the line and re-add.
 *
 * Editable only when `status === 'draft'`. The lines table disables every
 * InlineCell when posted/cancelled, so this hook never fires outside the
 * draft window.
 */
export function useUpdateReceiptLine(stockReceiptId: number, projectId?: number) {
  const qc = useQueryClient()
  return useAppsInventoryApiUpdateLine({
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
