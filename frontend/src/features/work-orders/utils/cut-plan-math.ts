/**
 * Pure helpers for cut plan editor — port from prototype's CutPlanEditor.jsx
 * (`rebuildLot`, `applyJoinsToLot`, `placementsOf`/`remnantOf`/`scrapOf`/
 * `borrowedOf`, `availableRemnant`, `computeTaskCounts`, `partCodeOf`).
 *
 * All helpers are pure: same input → same output, no React state, no side
 * effects. They drive both the visual layer (segments → bar geometry) and
 * the submit-payload builder (lots → CutPlanReplaceIn lines).
 */
import type {
  BorrowedSegment,
  EditableLot,
  EditableSegment,
  JoinedPart,
  PlacementSegment,
  RemnantSegment,
  ScrapSegment,
} from '../types/cut-plan-edit'

export const placementsOf = (lot: EditableLot): PlacementSegment[] =>
  lot.segments.filter((s): s is PlacementSegment => s.kind === 'placement')

export const remnantOf = (lot: EditableLot): number => {
  const seg = lot.segments.find((s): s is RemnantSegment => s.kind === 'remnant')
  return seg?.size ?? 0
}

export const scrapOf = (lot: EditableLot): number => {
  const seg = lot.segments.find((s): s is ScrapSegment => s.kind === 'scrap')
  return seg?.size ?? 0
}

export const borrowedOf = (lot: EditableLot): BorrowedSegment[] =>
  lot.segments.filter((s): s is BorrowedSegment => s.kind === 'borrowed')

export const partCodeOf = (seg: EditableSegment): string | null => {
  if (seg.kind !== 'placement') return null
  if (seg.partKey) return seg.partKey
  const fromName = seg.partName.split(/\s+/)[0]
  return fromName || '?'
}

/**
 * Rebuild lot segments given new placements list. Remnant computed as
 * source - Σplacements - N*kerf - scrap, capped at 0.
 *
 * Drop scrap segment if size <= 0.
 */
export function rebuildLot(
  lot: EditableLot,
  placements: PlacementSegment[],
  opts: { kerf?: number; scrap?: number } = {},
): EditableLot {
  const kerf = Math.max(0, opts.kerf ?? lot.kerfMm ?? 0)
  const scrapExisting = scrapOf(lot)
  const scrap = opts.scrap ?? scrapExisting
  const used = placements.reduce((s, p) => s + p.size, 0)
  const kerfTotal = placements.length * kerf
  const remnant = Math.max(0, lot.sourceLengthMm - used - kerfTotal - scrap)
  const segments: EditableSegment[] = [
    ...placements,
    { kind: 'remnant', label: 'R', size: remnant },
  ]
  if (scrap > 0) segments.push({ kind: 'scrap', label: 'S', size: scrap })
  return { ...lot, kerfMm: kerf, segments }
}

/**
 * Derived view: cut borrowed pieces (from welded joins) out of this lot's
 * remnant. Returns a new lot with `borrowed` segments inserted between
 * placements and remnant; remnant shrunk accordingly.
 *
 * Used by EditableCutPlanBar to render blue striped borrowed segments
 * + by `availableRemnant` to determine how much remnant is free for new ops.
 */
export function applyJoinsToLot(lot: EditableLot, joinedParts: readonly JoinedPart[]): EditableLot {
  const borrowed: BorrowedSegment[] = joinedParts.flatMap((j) =>
    j.pieces
      .filter((p) => p.fromLot === lot.id)
      .map(
        (p): BorrowedSegment => ({
          kind: 'borrowed',
          label: j.id,
          size: p.size,
          partName: j.partName,
          joinId: j.id,
        }),
      ),
  )
  if (borrowed.length === 0) return lot
  const placements = placementsOf(lot)
  const oldRemnant = remnantOf(lot)
  const scrapSeg = lot.segments.find((s): s is ScrapSegment => s.kind === 'scrap')
  const borrowedTotal = borrowed.reduce((s, b) => s + b.size, 0)
  // Each borrowed piece consumes a kerf cut, just like a placement.
  // Backend length-conservation: Σ_all + N_all * kerf + remnant + scrap = source_length,
  // where N_all includes join segments.
  const borrowedKerfTotal = borrowed.length * (lot.kerfMm || 0)
  const newRemnant = Math.max(0, oldRemnant - borrowedTotal - borrowedKerfTotal)
  const segments: EditableSegment[] = [
    ...placements,
    ...borrowed,
    { kind: 'remnant', label: 'R', size: newRemnant },
  ]
  if (scrapSeg) segments.push(scrapSeg)
  return { ...lot, segments }
}

export const availableRemnant = (lot: EditableLot, joinedParts: readonly JoinedPart[]): number =>
  remnantOf(applyJoinsToLot(lot, joinedParts))

/**
 * Aggregate placement counts + per-part length list across all lots + joined parts.
 *
 * Used to drive task auto-sync diff: `task.quantity = counts[partKey]`.
 */
export function computeTaskCounts(
  lots: readonly EditableLot[],
  joinedParts: readonly JoinedPart[],
): { counts: Record<string, number>; norms: Record<string, number> } {
  const counts: Record<string, number> = {}
  const lengths: Record<string, number[]> = {}
  for (const lot of lots) {
    for (const seg of lot.segments) {
      if (seg.kind !== 'placement') continue
      const code = partCodeOf(seg)
      if (!code) continue
      counts[code] = (counts[code] || 0) + 1
      const bucket = lengths[code] ?? []
      bucket.push(seg.size)
      lengths[code] = bucket
    }
  }
  for (const j of joinedParts) {
    const code = j.partKey || '?'
    counts[code] = (counts[code] || 0) + 1
    const total = j.pieces.reduce((s, p) => s + p.size, 0)
    const bucket = lengths[code] ?? []
    bucket.push(total)
    lengths[code] = bucket
  }
  const norms: Record<string, number> = {}
  for (const [k, bucket] of Object.entries(lengths)) {
    norms[k] = Math.round(bucket.reduce((s, x) => s + x, 0) / bucket.length)
  }
  return { counts, norms }
}
