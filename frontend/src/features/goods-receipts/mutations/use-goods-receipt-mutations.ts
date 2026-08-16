import {
  appsWarehouseApiCreateGoodsReceipt,
  appsWarehouseApiCreateGoodsReceiptEmptyDraft,
  appsWarehouseApiDeleteGoodsReceipt,
  appsWarehouseApiPostGoodsReceipt,
  appsWarehouseApiUnpostGoodsReceipt,
  appsWarehouseApiUpdateGoodsReceipt,
  getAppsWarehouseApiGetGoodsReceiptQueryKey,
  getAppsWarehouseApiListGoodsReceiptsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { GoodsReceiptCreateIn } from '@/lib/api/generated/types.ts/goodsReceiptCreateIn'
import type { GoodsReceiptUpdateIn } from '@/lib/api/generated/types.ts/goodsReceiptUpdateIn'
import { useMutation, useQueryClient } from '@tanstack/react-query'

function invalidateGRQueries(qc: ReturnType<typeof useQueryClient>, goodsReceiptId?: number) {
  qc.invalidateQueries({
    queryKey: getAppsWarehouseApiListGoodsReceiptsQueryKey(),
    exact: false,
  })
  if (goodsReceiptId !== undefined) {
    qc.invalidateQueries({ queryKey: getAppsWarehouseApiGetGoodsReceiptQueryKey(goodsReceiptId) })
  }
  qc.invalidateQueries({ queryKey: ['storekeeping'] })
  qc.invalidateQueries({ queryKey: ['inventory'] })
}

export function useCreateGoodsReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: GoodsReceiptCreateIn) => appsWarehouseApiCreateGoodsReceipt(payload),
    onSuccess: () => invalidateGRQueries(qc),
  })
}

export function useCreateGoodsReceiptEmptyDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsWarehouseApiCreateGoodsReceiptEmptyDraft(),
    onSuccess: () => invalidateGRQueries(qc),
  })
}

export function useUpdateGoodsReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: GoodsReceiptUpdateIn }) =>
      appsWarehouseApiUpdateGoodsReceipt(id, payload),
    onSuccess: (_data, vars) => invalidateGRQueries(qc, vars.id),
  })
}

export function usePostGoodsReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => appsWarehouseApiPostGoodsReceipt(id),
    onSuccess: (_data, id) => invalidateGRQueries(qc, id),
  })
}

export function useUnpostGoodsReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => appsWarehouseApiUnpostGoodsReceipt(id),
    onSuccess: (_data, id) => invalidateGRQueries(qc, id),
  })
}

export function useDeleteGoodsReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => appsWarehouseApiDeleteGoodsReceipt(id),
    onSuccess: () => invalidateGRQueries(qc),
  })
}
