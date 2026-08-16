import { draggable, dropTargetForElements } from '@atlaskit/pragmatic-drag-and-drop/element/adapter'
import { useEffect, useRef, useState } from 'react'

import type { GlobalTreeRow } from './use-global-tree-flatten'

export type DragPayload =
  | {
      role: 'part'
      id: number
      projectId: number
      code: string
    }
  | {
      role: 'assembly'
      id: number
      projectId: number
      code: string
    }
  | {
      role: 'material'
      id: number
      code: string
    }
  | {
      role: 'folder'
      id: number
      projectId: number | null
      code: string
    }

interface UseGlobalTreeDndArgs {
  row: GlobalTreeRow
  enabled: boolean
  /** Drop on a folder row (same-project for Part/Asm, global for Material). */
  onMoveItemToFolder?: (
    item: { kind: 'part' | 'assembly' | 'material'; id: number; projectId: number | null },
    targetGroupId: number | null,
    targetProjectId: number | null,
  ) => void
  /** Drop a Part / sub-Asm onto an Assembly → POST AssemblyComponent. */
  onAttachToAssembly?: (
    source: { kind: 'part' | 'assembly'; id: number; projectId: number },
    targetAssemblyId: number,
    targetProjectId: number,
  ) => void
  /** Drop a Material onto a Part → PATCH part.material_id. */
  onAttachMaterialToPart?: (materialId: number, partId: number, projectId: number) => void
}

/**
 * Wires a global-tree row as both draggable AND drop-target where applicable.
 * Validates cross-project drops on the frontend so a toast can surface before
 * the round-trip; backend independently rejects via `ValidationError`.
 */
export function useGlobalTreeDnd(args: UseGlobalTreeDndArgs) {
  const { row, enabled } = args
  const ref = useRef<HTMLDivElement | null>(null)
  const [isDragOver, setIsDragOver] = useState(false)
  const [isDragging, setIsDragging] = useState(false)

  useEffect(() => {
    if (!enabled) return
    const el = ref.current
    if (!el) return
    const cleanups: Array<() => void> = []

    // ────────────── draggable
    const dragPayload = makeDragPayload(row)
    if (dragPayload) {
      cleanups.push(
        draggable({
          element: el,
          getInitialData: () => dragPayload as unknown as Record<string, unknown>,
          onDragStart: () => setIsDragging(true),
          onDrop: () => setIsDragging(false),
        }),
      )
    }

    // ────────────── drop-target
    // Folder rows + section headers (project-header / global-header) accept
    // items. Headers map to "no folder" — they pin a target group_id=null,
    // mirroring how ungrouped items now render at depth 1 inline with folders.
    if (row.kind === 'folder' || row.kind === 'project-header' || row.kind === 'global-header') {
      cleanups.push(
        dropTargetForElements({
          element: el,
          getData: () => ({
            targetKind: 'folder',
            folderId: row.entityId,
            projectId: row.projectId,
          }),
          canDrop: ({ source }) => canDropOnFolder(source.data as DragPayload, row),
          onDragEnter: () => setIsDragOver(true),
          onDragLeave: () => setIsDragOver(false),
          onDrop: ({ source }) => {
            setIsDragOver(false)
            const payload = source.data as DragPayload
            if (!canDropOnFolder(payload, row)) return
            const targetGroupId = row.kind === 'folder' ? row.entityId : null
            if (payload.role === 'part' || payload.role === 'assembly') {
              args.onMoveItemToFolder?.(
                { kind: payload.role, id: payload.id, projectId: payload.projectId },
                targetGroupId,
                row.projectId,
              )
            } else if (payload.role === 'material') {
              args.onMoveItemToFolder?.(
                { kind: 'material', id: payload.id, projectId: null },
                targetGroupId,
                null,
              )
            }
          },
        }),
      )
    }

    // Assembly rows accept Part / sub-Asm drops → POST AssemblyComponent.
    if (row.kind === 'assembly') {
      cleanups.push(
        dropTargetForElements({
          element: el,
          getData: () => ({
            targetKind: 'assembly',
            assemblyId: row.entityId,
            projectId: row.projectId,
          }),
          canDrop: ({ source }) => canDropOnAssembly(source.data as DragPayload, row),
          onDragEnter: () => setIsDragOver(true),
          onDragLeave: () => setIsDragOver(false),
          onDrop: ({ source }) => {
            setIsDragOver(false)
            const payload = source.data as DragPayload
            if (!canDropOnAssembly(payload, row)) return
            if (row.projectId == null) return
            if (payload.role === 'part' || payload.role === 'assembly') {
              args.onAttachToAssembly?.(
                { kind: payload.role, id: payload.id, projectId: payload.projectId },
                row.entityId,
                row.projectId,
              )
            }
          },
        }),
      )
    }

    // Part rows accept Material drops → PATCH part.material_id.
    if (row.kind === 'part') {
      cleanups.push(
        dropTargetForElements({
          element: el,
          getData: () => ({
            targetKind: 'part',
            partId: row.entityId,
            projectId: row.projectId,
          }),
          canDrop: ({ source }) => (source.data as DragPayload).role === 'material',
          onDragEnter: () => setIsDragOver(true),
          onDragLeave: () => setIsDragOver(false),
          onDrop: ({ source }) => {
            setIsDragOver(false)
            const payload = source.data as DragPayload
            if (payload.role !== 'material') return
            if (row.projectId == null) return
            args.onAttachMaterialToPart?.(payload.id, row.entityId, row.projectId)
          },
        }),
      )
    }

    return () => {
      for (const c of cleanups) c()
    }
  }, [row, enabled, args])

  return { ref, isDragOver, isDragging }
}

function makeDragPayload(row: GlobalTreeRow): DragPayload | null {
  if (row.kind === 'material') {
    return { role: 'material', id: row.entityId, code: row.code }
  }
  if (row.kind === 'part' || row.kind === 'component') {
    // `component` rows still represent a Part by entityId; project comes from
    // the row context. `componentId` is preserved on the row for future
    // reorder semantics but not needed for "move to folder / attach to asm".
    if (row.projectId == null) return null
    return { role: 'part', id: row.entityId, projectId: row.projectId, code: row.code }
  }
  if (row.kind === 'assembly') {
    if (row.projectId == null) return null
    return { role: 'assembly', id: row.entityId, projectId: row.projectId, code: row.code }
  }
  return null
}

export function canDropOnFolder(payload: DragPayload, target: GlobalTreeRow): boolean {
  if (payload.role === 'folder') return false
  // "no folder" drop targets: real folder, project-header (sets group_id=null
  // within the project), or global-header (sets group_id=null for global
  // materials). The legacy `orphan-folder` kind is no longer emitted.
  if (
    target.kind !== 'folder' &&
    target.kind !== 'project-header' &&
    target.kind !== 'global-header'
  ) {
    return false
  }
  if (payload.role === 'material') {
    // Material must live in the global catalog (project_id IS NULL on the row).
    return target.projectId === null
  }
  if (payload.role === 'part' || payload.role === 'assembly') {
    // Part / Assembly stay within their project; never into global section.
    return target.projectId !== null && target.projectId === payload.projectId
  }
  return false
}

export function canDropOnAssembly(payload: DragPayload, target: GlobalTreeRow): boolean {
  if (target.kind !== 'assembly') return false
  if (target.projectId == null) return false
  if (payload.role === 'part' || payload.role === 'assembly') {
    // Same-project guard — backend rejects cross-project anyway, but blocking
    // in UI prevents the toast spam.
    if (payload.projectId !== target.projectId) return false
    // No self-drop (Assembly cannot become its own component).
    if (payload.role === 'assembly' && payload.id === target.entityId) return false
    return true
  }
  return false
}
