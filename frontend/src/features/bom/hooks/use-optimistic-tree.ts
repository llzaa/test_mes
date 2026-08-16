import type { StructureTreeOut } from '@/lib/api/generated/types.ts/structureTreeOut'
import { useOptimistic } from 'react'
import type { OptimisticAction } from '../types'

/**
 * Pure reducer for optimistic tree mutations during DnD. Called by
 * `useOptimistic` between the user's drop and the server confirmation;
 * if the server rejects the change, the next render's `serverTree` simply
 * doesn't reflect the move, so React snaps back to the canonical state.
 *
 * Skip rules:
 *  - move-component with unknown componentId → return input unchanged
 *    (defensive against stale UI state where a row got deleted between
 *    drag-start and drop-end).
 *
 * Immutability: every level we descend into is cloned. The input tree is
 * never modified. Tests verify by stringify-snapshot before/after.
 */
export function applyOptimisticAction(
  tree: StructureTreeOut,
  action: OptimisticAction,
): StructureTreeOut {
  let edge: StructureTreeOut['assemblies'][number]['components'][number] | null = null
  const stripped = tree.assemblies.map((a) => {
    const remaining = a.components.filter((c) => {
      if (c.id === action.componentId) {
        edge = c
        return false
      }
      return true
    })
    return remaining.length === a.components.length ? a : { ...a, components: remaining }
  })
  if (edge === null) return tree
  const reparented = stripped.map((a) =>
    a.id === action.newParentAssemblyId
      ? { ...a, components: [...a.components, edge as NonNullable<typeof edge>] }
      : a,
  )
  return { ...tree, assemblies: reparented }
}

/** Hook wrapper around `useOptimistic` exposing the reducer cleanly. */
export function useOptimisticTree(serverTree: StructureTreeOut) {
  return useOptimistic(serverTree, applyOptimisticAction)
}
