import {
  type OperationCreate,
  type OperationUpdate,
  operationsApi,
  refKeys,
} from '@/features/references/api'
import { useMutation, useQueryClient } from '@tanstack/react-query'

export function useCreateOperation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: OperationCreate) => operationsApi.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.operations() }),
  })
}

export function useUpdateOperation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: OperationUpdate }) =>
      operationsApi.update(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.operations() }),
  })
}

export function useDeleteOperation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => operationsApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: refKeys.operations() }),
  })
}
