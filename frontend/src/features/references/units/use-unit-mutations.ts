import { type UnitCreate, type UnitUpdate, refKeys, unitsApi } from '@/features/references/api'
import { useMutation, useQueryClient } from '@tanstack/react-query'

export function useCreateUnit() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: UnitCreate) => unitsApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.units() }),
  })
}

export function useUpdateUnit() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: UnitUpdate }) =>
      unitsApi.update(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.units() }),
  })
}

export function useDeleteUnit() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => unitsApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.units() }),
  })
}
