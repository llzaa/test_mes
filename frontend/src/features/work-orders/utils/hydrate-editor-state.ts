/**
 * Convert server-side CutPlanLine + Placement rows → editor in-memory EditableLot
 * + JoinedPart shapes. Inverse of CutPlanEditor.handleApply payload builder.
 *
 * Welded join detection: group placements by (task_line_id) WHERE is_join_segment=true;
 * each group → one JoinedPart з pieces sourced з CPLs.
 */
import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { CutPlanPlacementOut } from '@/lib/api/generated/types.ts/cutPlanPlacementOut'
import type { TaskLineOut } from '@/lib/api/generated/types.ts/taskLineOut'
import type { EditableLot, JoinedPart, PlacementSegment } from '../types/cut-plan-edit'

export function hydrateEditorState(
  cutPlanLines: readonly CutPlanLineOut[],
  placementsByLineId: ReadonlyMap<number, readonly CutPlanPlacementOut[]>,
  taskLines: readonly TaskLineOut[],
  kerfMm: number,
): { lots: EditableLot[]; joinedParts: JoinedPart[] } {
  const partNameByPartId = new Map<number, string>()
  for (const tl of taskLines) {
    if (tl.part_id != null) {
      partNameByPartId.set(tl.part_id, tl.part_name ?? tl.part_code ?? '')
    }
  }

  const lots: EditableLot[] = []
  const joinPiecesByTaskId = new Map<
    number,
    {
      partId: number
      partCode: string
      pieces: { fromLot: string; size: number }[]
    }
  >()

  const sortedCpls = cutPlanLines.slice().sort((a, b) => a.sort_order - b.sort_order)
  for (const cpl of sortedCpls) {
    const placements = placementsByLineId.get(cpl.id) ?? []
    const lotId = `SL-${cpl.id}`
    const sourceKind: 'lot' | 'msi' = cpl.source_material_stock_lot_id != null ? 'lot' : 'msi'
    const sourceId = (cpl.source_material_stock_lot_id ??
      cpl.source_material_stock_item_id) as number
    const regularPlacements: PlacementSegment[] = []
    const sortedPlacements = placements.slice().sort((a, b) => a.sort_order - b.sort_order)
    for (const p of sortedPlacements) {
      if (p.is_join_segment) {
        const existing = joinPiecesByTaskId.get(p.task_line_id) ?? {
          partId: p.part_id,
          partCode: p.part_code_snapshot,
          pieces: [],
        }
        existing.pieces.push({ fromLot: lotId, size: p.part_length_mm })
        joinPiecesByTaskId.set(p.task_line_id, existing)
      } else {
        regularPlacements.push({
          kind: 'placement',
          label: `P${cpl.id}-${p.sort_order}`,
          size: p.part_length_mm,
          partId: p.part_id,
          partKey: p.part_code_snapshot,
          partName: `${p.part_code_snapshot} ${partNameByPartId.get(p.part_id) ?? ''}`.trim(),
          taskLineId: p.task_line_id,
          isJoinSegment: false,
        })
      }
    }
    const segments: EditableLot['segments'] = [...regularPlacements]
    if (cpl.remnant_length_mm != null && cpl.remnant_length_mm > 0) {
      segments.push({ kind: 'remnant', label: 'R', size: cpl.remnant_length_mm })
    } else if (cpl.scrap_length_mm != null && cpl.scrap_length_mm > 0) {
      segments.push({ kind: 'scrap', label: 'S', size: cpl.scrap_length_mm })
    }
    lots.push({
      id: lotId,
      sourceKind,
      sourceId,
      sourceLengthMm: cpl.source_length_mm,
      kerfMm,
      segments,
    })
  }

  const joinedParts: JoinedPart[] = []
  let nextJoinId = 1
  for (const [taskLineId, entry] of joinPiecesByTaskId) {
    joinedParts.push({
      id: `J${nextJoinId++}`,
      partKey: entry.partCode,
      partName: `${entry.partCode} ${partNameByPartId.get(entry.partId) ?? ''}`.trim(),
      partId: entry.partId,
      taskLineId,
      pieces: entry.pieces,
    })
  }

  return { lots, joinedParts }
}
