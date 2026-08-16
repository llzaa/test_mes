import { customFetch } from '@/lib/api/fetcher'
import {
  appsWarehouseApiCreateTransfer,
  appsWarehouseApiDeleteTransfer,
  appsWarehouseApiPatchTransfer,
  appsWarehouseApiPostTransferEndpoint,
  appsWarehouseApiUnpostTransferEndpoint,
  getAppsWarehouseApiGetTransferQueryKey,
  getAppsWarehouseApiListTransfersQueryKey,
} from '@/lib/api/generated/endpoints'
import type { TransferIn } from '@/lib/api/generated/types.ts/transferIn'
import type { TransferOut } from '@/lib/api/generated/types.ts/transferOut'
import type { TransferPatch } from '@/lib/api/generated/types.ts/transferPatch'
import { useMutation, useQueryClient } from '@tanstack/react-query'

/**
 * Mutations for Transfer (Task 10 — warehouse-model plan).
 *
 * Backend endpoints:
 *  - `POST   /api/transfers`                     → create draft з lines
 *  - `PATCH  /api/transfers/{id}`                → update header + replace lines
 *  - `DELETE /api/transfers/{id}`                → delete draft only
 *  - `POST   /api/transfers/{id}/post`           → DRAFT → POSTED (moves stock)
 *  - `POST   /api/transfers/{id}/unpost`         → POSTED → DRAFT (reverses)
 */

function invalidateTransfer(qc: ReturnType<typeof useQueryClient>, transferId?: number) {
  qc.invalidateQueries({
    queryKey: getAppsWarehouseApiListTransfersQueryKey(),
    exact: false,
  })
  if (transferId !== undefined) {
    qc.invalidateQueries({
      queryKey: getAppsWarehouseApiGetTransferQueryKey(transferId),
    })
  }
  qc.invalidateQueries({ queryKey: ['inventory'] })
}

export function useCreateTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: TransferIn) => appsWarehouseApiCreateTransfer(data),
    onSuccess: () => invalidateTransfer(qc),
  })
}

/**
 * Створює порожній DRAFT (одноекранний flow, як MIN/GR) — `POST /api/transfers/drafts/`.
 * Склади/проєкт/рядки заповнюються у детальному редакторі.
 */
export function useCreateEmptyTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => customFetch<TransferOut>('/api/transfers/drafts/', { method: 'POST' }),
    onSuccess: () => invalidateTransfer(qc),
  })
}

export function usePatchTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ transferId, data }: { transferId: number; data: TransferPatch }) =>
      appsWarehouseApiPatchTransfer(transferId, data),
    onSuccess: (_d, v) => invalidateTransfer(qc, v.transferId),
  })
}

export function useDeleteTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ transferId }: { transferId: number }) =>
      appsWarehouseApiDeleteTransfer(transferId),
    onSuccess: () => invalidateTransfer(qc),
  })
}

export function usePostTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ transferId }: { transferId: number }) =>
      appsWarehouseApiPostTransferEndpoint(transferId),
    onSuccess: (_d, v) => invalidateTransfer(qc, v.transferId),
  })
}

export function useUnpostTransfer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ transferId }: { transferId: number }) =>
      appsWarehouseApiUnpostTransferEndpoint(transferId),
    onSuccess: (_d, v) => invalidateTransfer(qc, v.transferId),
  })
}
