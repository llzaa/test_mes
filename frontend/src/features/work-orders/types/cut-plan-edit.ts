/**
 * Local types for the cut plan editor. Used as in-memory representation
 * while in edit-mode; serialized to `CutPlanReplaceIn` on submit.
 */

export type EditableSegmentKind = 'placement' | 'remnant' | 'scrap' | 'borrowed'

export interface PlacementSegment {
  kind: 'placement'
  label: string
  size: number
  partKey: string | null
  partName: string
  partId: number
  taskLineId?: number | null
  isJoinSegment?: boolean
}

export interface RemnantSegment {
  kind: 'remnant'
  label: 'R'
  size: number
}

export interface ScrapSegment {
  kind: 'scrap'
  label: 'S'
  size: number
}

export interface BorrowedSegment {
  kind: 'borrowed'
  label: string // join id, e.g. 'J1'
  size: number
  partName: string
  joinId: string
}

export type EditableSegment = PlacementSegment | RemnantSegment | ScrapSegment | BorrowedSegment

export interface EditableLot {
  id: string // local label, e.g. 'SL-001' or 'SL-N001' (new); maps to backend source_id
  sourceKind: 'lot' | 'msi'
  sourceId: number // backend MaterialStockLot.id or MaterialStockItem.id
  sourceLengthMm: number
  kerfMm: number
  segments: EditableSegment[]
}

export interface JoinedPart {
  id: string // local label 'J1', 'J2', ...
  partKey: string
  partName: string
  partId: number
  taskLineId?: number | null
  pieces: { fromLot: string; size: number }[]
}

export interface PlacementFromBar {
  segLabel: string
  newSize: number
  oldSize: number
  lot: EditableLot
}
