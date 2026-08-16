import {
  type WarehouseCreate,
  type WarehouseUpdate,
  refKeys,
  warehousesApi,
} from '@/features/references/api'
import { useMutation, useQueryClient } from '@tanstack/react-query'

export function useCreateWarehouse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: WarehouseCreate) => warehousesApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.warehouses() }),
  })
}

export function useUpdateWarehouse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: WarehouseUpdate }) =>
      warehousesApi.update(id, payload),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: refKeys.warehouses() })
      qc.invalidateQueries({ queryKey: refKeys.warehouse(vars.id) })
    },
  })
}

export function useDeleteWarehouse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => warehousesApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.warehouses() }),
  })
}
