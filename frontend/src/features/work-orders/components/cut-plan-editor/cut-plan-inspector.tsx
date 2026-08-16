import type { SourceOption } from '../../queries/material-sources-query'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import { availableRemnant, placementsOf } from '../../utils/cut-plan-math'
import {
  AddJoinForm,
  AddPlacementForm,
  AddSlabForm,
  EditPlacementForm,
  type PartOption,
} from './cut-plan-inspector-forms'

export type InspectorMode =
  | { kind: 'none' }
  | { kind: 'add-slab' }
  | { kind: 'add-join' }
  | { kind: 'add-placement'; lotId: string }
  | { kind: 'edit-placement'; lotId: string; segLabel: string }

interface Props {
  mode: InspectorMode
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
  kerf: number
  partOptions: readonly PartOption[]
  sourceOptions: readonly SourceOption[]
  onChangePart: (lotId: string, segLabel: string, partId: number) => void
  onChangeSize: (lotId: string, segLabel: string, sizeMm: number) => void
  onMove: (lotId: string, segLabel: string, dir: -1 | 1) => void
  onDelete: (lotId: string, segLabel: string) => void
  onAddPlacement: (lotId: string, partId: number, sizeMm: number) => void
  onAddSlab: (option: SourceOption) => void
  onAddJoin: (partId: number, pieces: { fromLot: string; size: number }[]) => void
  onClose: () => void
}

/** Bottom toolbar dispatcher — renders one of 4 forms или idle hint. */
export function CutPlanInspector({
  mode,
  lots,
  joinedParts,
  kerf,
  partOptions,
  sourceOptions,
  onChangePart,
  onChangeSize,
  onMove,
  onDelete,
  onAddPlacement,
  onAddSlab,
  onAddJoin,
  onClose,
}: Props) {
  if (mode.kind === 'none') {
    return (
      <div className="border-t border-border bg-secondary/40 px-4 py-2.5 font-mono text-[11.5px] text-muted-foreground">
        — клікніть placement щоб редагувати · клікніть на залишок щоб додати —
      </div>
    )
  }
  if (mode.kind === 'add-slab') {
    return <AddSlabForm sourceOptions={sourceOptions} onCancel={onClose} onConfirm={onAddSlab} />
  }
  if (mode.kind === 'add-join') {
    return (
      <AddJoinForm
        lots={lots}
        joinedParts={joinedParts}
        partOptions={partOptions}
        onCancel={onClose}
        onConfirm={onAddJoin}
      />
    )
  }
  if (mode.kind === 'add-placement') {
    const lot = lots.find((l) => l.id === mode.lotId)
    if (!lot) return null
    return (
      <AddPlacementForm
        lot={lot}
        joinedParts={joinedParts}
        kerf={kerf}
        partOptions={partOptions}
        onCancel={onClose}
        onConfirm={(partId, size) => onAddPlacement(mode.lotId, partId, size)}
      />
    )
  }
  // edit-placement
  const lot = lots.find((l) => l.id === mode.lotId)
  if (!lot) return null
  const placements = placementsOf(lot)
  const seg = placements.find((p): p is PlacementSegment => p.label === mode.segLabel)
  if (!seg) return null
  const idx = placements.findIndex((p) => p.label === mode.segLabel)
  const remnant = availableRemnant(lot, joinedParts)
  const maxSize = seg.size + remnant
  return (
    <EditPlacementForm
      lot={lot}
      seg={seg}
      idx={idx}
      placementsLength={placements.length}
      maxSize={maxSize}
      partOptions={partOptions}
      onChangePart={(partId) => onChangePart(mode.lotId, mode.segLabel, partId)}
      onChangeSize={(size) => onChangeSize(mode.lotId, mode.segLabel, size)}
      onMove={(dir) => onMove(mode.lotId, mode.segLabel, dir)}
      onDelete={() => onDelete(mode.lotId, mode.segLabel)}
      onClose={onClose}
    />
  )
}
