import {
  appsInventoryApiCreateReceiptEmptyDraft,
  appsInventoryApiUpdateReceipt,
  getAppsInventoryApiListReceiptsGlobalQueryKey,
} from '@/lib/api/generated/endpoints'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Mutation wrapper: create-and-fill a stock receipt in one click.
 *
 * Backend (global URLs only, after scoped removal):
 *   1. `POST /api/stock-receipts/drafts/`   → empty draft (project=None)
 *   2. `PUT  /api/stock-receipts/{id}`      → fill {project_id, title, ...}
 *
 * Same caller signature as before — page passes `{ projectId, data }`.
 * If step 2 fails, an orphan empty draft remains visible in the global
 * receipts list (universal post/unpost pattern — DRAFT-ы можна resume).
 */
interface UseCreateReceiptOptions {
  onSuccess?: (receipt: StockReceiptOut) => void
  onError?: (err: unknown) => void
}

interface CreateReceiptVariables {
  projectId: number
  data: {
    title: string
    document_number: string
    notes: string
  }
}

export function useCreateReceipt(options: UseCreateReceiptOptions = {}) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (variables: CreateReceiptVariables): Promise<StockReceiptOut> => {
      const draft = (await appsInventoryApiCreateReceiptEmptyDraft()) as unknown as StockReceiptOut
      const filled = (await appsInventoryApiUpdateReceipt(draft.id, {
        project_id: variables.projectId,
        title: variables.data.title,
        document_number: variables.data.document_number,
        notes: variables.data.notes,
      })) as unknown as StockReceiptOut
      return filled
    },
    onSuccess: (receipt, variables) => {
      qc.invalidateQueries({
        queryKey: getAppsInventoryApiListReceiptsGlobalQueryKey({
          project_id: variables.projectId,
        }),
      })
      options.onSuccess?.(receipt)
    },
    onError: (err) => {
      options.onError?.(err)
    },
  })
}
