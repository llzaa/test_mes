import { Route } from '@/routes/projects/$projectId/_layout/nomenclature'
import { useNavigate } from '@tanstack/react-router'
import { useCallback } from 'react'
import { type SelectedNodeRef, makeNodeKey, parseNodeKey } from '../types'

export interface SelectedNodeState {
  selected: SelectedNodeRef | null
  selectByRef: (ref: SelectedNodeRef) => void
  clear: () => void
}

export function useSelectedNode(): SelectedNodeState {
  const navigate = useNavigate({ from: Route.fullPath })
  const search = Route.useSearch()

  const selected = (() => {
    if (!search.node) return null
    const parsed = parseNodeKey(search.node)
    if (!parsed) return null
    if ('kind' in parsed && parsed.kind === 'new') return null
    return parsed as SelectedNodeRef
  })()

  const selectByRef = useCallback(
    (ref: SelectedNodeRef) => {
      void navigate({
        search: (prev) => ({ ...prev, node: makeNodeKey(ref) }),
      })
    },
    [navigate],
  )

  const clear = useCallback(() => {
    void navigate({
      search: (prev) => {
        const { node: _node, kind: _kind, ...rest } = prev
        return rest
      },
    })
  }, [navigate])

  return { selected, selectByRef, clear }
}
