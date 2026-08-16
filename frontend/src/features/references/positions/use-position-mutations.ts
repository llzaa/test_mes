import {
  type PositionCreate,
  type PositionUpdate,
  positionsApi,
  refKeys,
} from '@/features/references/api'
import { useMutation, useQueryClient } from '@tanstack/react-query'

export function useCreatePosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: PositionCreate) => positionsApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.positions() }),
  })
}

export function useUpdatePosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: PositionUpdate }) =>
      positionsApi.update(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.positions() }),
  })
}

export function useDeletePosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => positionsApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.positions() }),
  })
}
