import { Route } from '@/routes/_app/nomenclature'
import { useNavigate } from '@tanstack/react-router'
import { useCallback } from 'react'

import {
  type GlobalSelected,
  type GlobalSelectedKind,
  type NodeKind,
  makeGlobalNodeKey,
  parseGlobalNodeKey,
} from '../types'

export interface GlobalSelectedNodeState {
  selected: GlobalSelected
  selectByRef: (ref: {
    kind: GlobalSelectedKind
    entityId: number
    projectId: number | null
  }) => void
  startCreate: (
    kind: NodeKind,
    opts?: { projectId?: number | null; groupId?: number | null },
  ) => void
  enterEdit: () => void
  exitEdit: () => void
  clear: () => void
}

/**
 * URL-state hook for the global Nomenclature page. Mirrors `useSelectedNode`
 * but with a wider key space (Material / Part / Assembly / Group + `new`)
 * and explicit project/group disambiguators.
 */
export function useGlobalSelectedNode(): GlobalSelectedNodeState {
  const navigate = useNavigate({ from: Route.fullPath })
  const search = Route.useSearch()

  const selected: GlobalSelected = (() => {
    if (!search.node) return null
    const parsed = parseGlobalNodeKey(search.node)
    if (!parsed) return null
    if ('kind' in parsed && parsed.kind === 'new') {
      return {
        kind: 'new',
        preselectKind: search.kind ?? 'part',
        projectId: search.project ?? null,
        groupId: search.group ?? null,
      }
    }
    return {
      kind: parsed.kind,
      entityId: parsed.entityId,
      projectId: search.project ?? null,
    }
  })()

  const selectByRef = useCallback<GlobalSelectedNodeState['selectByRef']>(
    (ref) => {
      void navigate({
        search: (prev) => ({
          ...prev,
          node: makeGlobalNodeKey(ref.kind, ref.entityId),
          project: ref.projectId ?? undefined,
          // Drop edit-mode and create-context noise on selection.
          mode: undefined,
          kind: undefined,
          group: undefined,
        }),
      })
    },
    [navigate],
  )

  const startCreate = useCallback<GlobalSelectedNodeState['startCreate']>(
    (kind, opts) => {
      void navigate({
        search: (prev) => ({
          ...prev,
          node: 'new',
          kind,
          project: opts?.projectId ?? undefined,
          group: opts?.groupId ?? undefined,
          mode: undefined,
        }),
      })
    },
    [navigate],
  )

  const enterEdit = useCallback(() => {
    void navigate({ search: (prev) => ({ ...prev, mode: 'edit' as const }) })
  }, [navigate])

  const exitEdit = useCallback(() => {
    void navigate({
      search: (prev) => {
        const { mode: _mode, ...rest } = prev
        return rest
      },
    })
  }, [navigate])

  const clear = useCallback(() => {
    void navigate({
      search: (prev) => {
        const {
          node: _node,
          kind: _kind,
          project: _project,
          group: _group,
          mode: _mode,
          ...rest
        } = prev
        return rest
      },
    })
  }, [navigate])

  return { selected, selectByRef, startCreate, enterEdit, exitEdit, clear }
}
