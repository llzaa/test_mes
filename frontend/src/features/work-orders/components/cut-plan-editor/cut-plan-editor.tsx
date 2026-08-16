import './cut-plan-keyframes.css'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Check, Flame, Plus, RotateCw } from 'lucide-react'
import { useMemo, useState } from 'react'

import { useReplaceCutPlan } from '../../hooks/use-replace-cut-plan'
import { type SourceOption, cutPlanSourcesQuery } from '../../queries/material-sources-query'
import type { CutPlanReplaceOutput } from '../../schemas/cut-plan-replace.schema'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  computeTaskCounts,
  placementsOf,
  rebuildLot,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'

import { CutPlanInspector, type InspectorMode } from './cut-plan-inspector'
import type { PartOption } from './cut-plan-inspector-forms'
import { CutPlanLegend } from './cut-plan-legend'
import { CutPlanSyncBadge } from './cut-plan-sync-badge'
import { EditableCutPlanBar } from './editable-cut-plan-bar'
import { EfficiencyStrip } from './efficiency-strip'
import { JoinedSection } from './joined-section'
import { type ResizeFb, ResizeFeedback } from './resize-feedback'
import { SlabHeader } from './slab-header'

interface Props {
  workOrderId: number
  initialLots: readonly EditableLot[]
  initialJoinedParts: readonly JoinedPart[]
  initialKerfMm: number
  partOptions: readonly PartOption[]
  onCommit: () => void
  onCancel: () => void
}

/**
 * CutPlanEditor — full edit-mode shell. Owns:
 *   - draft lots / joinedParts / kerf as local state (атомарний commit на «Готово»)
 *   - inspector mode (none / add-placement / add-slab / add-join / edit-placement)
 *   - diff badge vs initial baseline (counts of changed tasks)
 *   - replace mutation
 *
 * On «Готово» — builds CutPlanReplaceIn payload, calls mutation, on success
 * calls `onCommit()` (parent tears down editor, refetches lots from server).
 * On «Скинути» — discards local state, calls `onCancel()`.
 */
export function CutPlanEditor({
  workOrderId,
  initialLots,
  initialJoinedParts,
  initialKerfMm,
  partOptions,
  onCommit,
  onCancel,
}: Props) {
  const [lots, setLots] = useState<readonly EditableLot[]>(initialLots)
  const [joinedParts, setJoinedParts] = useState<readonly JoinedPart[]>(initialJoinedParts)
  const [kerf, setKerf] = useState(initialKerfMm)
  const [mode, setMode] = useState<InspectorMode>({ kind: 'none' })
  const [inlineErrors, setInlineErrors] = useState<ReadonlyMap<string, Set<string>>>(new Map())
  const [resizeFb, setResizeFb] = useState<ResizeFb | null>(null)

  const sources = useSuspenseQuery(cutPlanSourcesQuery(workOrderId)).data
  const { trigger, isPending } = useReplaceCutPlan(workOrderId)

  const baselineCounts = useMemo(
    () => computeTaskCounts(initialLots, initialJoinedParts).counts,
    [initialLots, initialJoinedParts],
  )
  const currentCounts = useMemo(
    () => computeTaskCounts(lots, joinedParts).counts,
    [lots, joinedParts],
  )
  const planDiff = useMemo(() => {
    const keys = new Set([...Object.keys(baselineCounts), ...Object.keys(currentCounts)])
    let changed = 0
    for (const k of keys) {
      if ((baselineCounts[k] || 0) !== (currentCounts[k] || 0)) changed++
    }
    return { dirty: changed > 0, changed }
  }, [baselineCounts, currentCounts])

  // ── Mutators ────────────────────────────────────────────────────
  const updateLot = (lotId: string, mutator: (l: EditableLot) => EditableLot) =>
    setLots((curr) => curr.map((l) => (l.id === lotId ? mutator(l) : l)))

  const handleResize = (lotId: string, segLabel: string, newSize: number) =>
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).map((p) =>
        p.label === segLabel ? { ...p, size: newSize } : p,
      )
      return rebuildLot(lot, placements, { kerf })
    })

  const handleChangePart = (lotId: string, segLabel: string, partId: number) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).map((p) =>
        p.label === segLabel
          ? { ...p, partId, partKey: part.code, partName: `${part.code} ${part.name}` }
          : p,
      )
      return rebuildLot(lot, placements, { kerf })
    })
  }

  const handleDeletePlacement = (lotId: string, segLabel: string) => {
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).filter((p) => p.label !== segLabel)
      return rebuildLot(lot, placements, { kerf })
    })
    setMode({ kind: 'none' })
  }

  const handleMovePlacement = (lotId: string, segLabel: string, dir: -1 | 1) =>
    updateLot(lotId, (lot) => {
      const placements = placementsOf(lot).slice()
      const idx = placements.findIndex((p) => p.label === segLabel)
      const nextIdx = idx + dir
      if (idx < 0 || nextIdx < 0 || nextIdx >= placements.length) return lot
      const [moved] = placements.splice(idx, 1)
      if (!moved) return lot
      placements.splice(nextIdx, 0, moved)
      return rebuildLot(lot, placements, { kerf })
    })

  const handleAddPlacement = (lotId: string, partId: number, sizeMm: number) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    updateLot(lotId, (lot) => {
      const allLabels = new Set<string>()
      for (const l of lots) {
        for (const s of l.segments) {
          if (s.kind === 'placement') allLabels.add(s.label)
        }
      }
      let n = 1
      while (allLabels.has(`P${n}`)) n++
      const newSeg: PlacementSegment = {
        kind: 'placement',
        label: `P${n}`,
        size: sizeMm,
        partId,
        partKey: part.code,
        partName: `${part.code} ${part.name}`,
        isJoinSegment: false,
      }
      return rebuildLot(lot, [...placementsOf(lot), newSeg], { kerf })
    })
    setMode({ kind: 'none' })
  }

  const handleAddSlab = (opt: SourceOption) => {
    const newLot: EditableLot = {
      id: `${opt.kind === 'lot' ? 'SL' : 'MSI'}-${opt.source_id}-${Date.now() % 10000}`,
      sourceKind: opt.kind,
      sourceId: opt.source_id,
      sourceLengthMm: opt.length_mm,
      kerfMm: kerf,
      segments: [],
    }
    const rebuilt = rebuildLot(newLot, [], { kerf })
    setLots((curr) => [...curr, rebuilt])
    setMode({ kind: 'none' })
  }

  const handleDeleteSlab = (lot: EditableLot) => {
    setLots((curr) => curr.filter((l) => l.id !== lot.id))
    // Drop join groups that referenced the deleted slab to prevent orphan pieces
    // (otherwise the join still points to a non-existent fromLot and submit fails).
    setJoinedParts((curr) => curr.filter((j) => j.pieces.every((p) => p.fromLot !== lot.id)))
  }

  const handleAddJoin = (partId: number, pieces: { fromLot: string; size: number }[]) => {
    const part = partOptions.find((p) => p.part_id === partId)
    if (!part) return
    const ids = new Set(joinedParts.map((j) => j.id))
    let n = 1
    while (ids.has(`J${n}`)) n++
    setJoinedParts((curr) => [
      ...curr,
      {
        id: `J${n}`,
        partKey: part.code,
        partName: `${part.code} ${part.name}`,
        partId,
        pieces,
      },
    ])
    setMode({ kind: 'none' })
  }

  const handleDeleteJoin = (joinId: string) =>
    setJoinedParts((curr) => curr.filter((j) => j.id !== joinId))

  const setKerfSafe = (next: number) => {
    setKerf(next)
    setLots((curr) => curr.map((l) => rebuildLot(l, placementsOf(l), { kerf: next })))
  }

  // ── Submit ─────────────────────────────────────────────────────
  const handleApply = async () => {
    setInlineErrors(new Map())
    const payload: CutPlanReplaceOutput = {
      kerf_mm: kerf,
      lines: lots.map((lot, lotIdx) => {
        const view = applyJoinsToLot(lot, joinedParts)
        const placements = placementsOf(view)
        const joinPlacements = joinedParts.flatMap((j) =>
          j.pieces
            .filter((p) => p.fromLot === lot.id)
            .map((p) => ({
              task_line_id: j.taskLineId ?? null,
              part_id: j.partId,
              length_mm: p.size,
              is_join_segment: true,
              sort_order: 0,
            })),
        )
        const merged = [
          ...placements.map((p, i) => ({
            task_line_id: p.taskLineId ?? null,
            part_id: p.partId,
            length_mm: p.size,
            is_join_segment: p.isJoinSegment ?? false,
            sort_order: i,
          })),
          ...joinPlacements.map((p, i) => ({
            ...p,
            sort_order: placements.length + i,
          })),
        ]
        return {
          source_material_stock_lot_id: lot.sourceKind === 'lot' ? lot.sourceId : null,
          source_material_stock_item_id: lot.sourceKind === 'msi' ? lot.sourceId : null,
          source_length_mm: lot.sourceLengthMm,
          placements: merged,
          remnant_length_mm: remnantOf(view) || null,
          scrap_length_mm: scrapOf(view) || null,
          sort_order: lotIdx,
        }
      }),
    }
    try {
      await trigger(payload)
      onCommit()
    } catch (err) {
      const e = err as unknown as { response?: { data?: { errors?: { lines?: string[] } } } }
      const lineErrs = e?.response?.data?.errors?.lines ?? []
      const labels = new Set<string>()
      for (const msg of lineErrs) {
        const m = msg.match(/placement\[(\d+)\]/)
        if (m) labels.add(`P${Number(m[1]) + 1}`)
      }
      setInlineErrors(new Map([['__global__', labels]]))
    }
  }

  return (
    <div className="flex flex-col gap-3 p-3" data-slot="cut-plan-editor">
      <EfficiencyStrip lots={lots} joinedParts={joinedParts} />
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-card px-3 py-2">
        <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {messages.cutPlan.editor.labels.kerf}
        </Label>
        <Input
          type="number"
          value={kerf}
          onChange={(e) => setKerfSafe(Math.min(20, Math.max(0, Number(e.target.value) || 0)))}
          min={0}
          max={20}
          step={1}
          className="h-8 w-16 font-mono"
        />
        <span className="text-[10px] text-muted-foreground">мм</span>
        <span className="mx-1 h-5 w-px bg-border" />
        <Button size="sm" variant="ghost" onClick={() => setMode({ kind: 'add-slab' })}>
          <Plus className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addSource}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setMode({ kind: 'add-join' })}
          disabled={lots.length < 2}
        >
          <Flame className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addJoin}
        </Button>
        <span className="ml-auto flex items-center gap-2">
          <CutPlanSyncBadge dirty={planDiff.dirty} changedCount={planDiff.changed} />
          {planDiff.dirty && (
            <Button size="sm" variant="ghost" onClick={onCancel} disabled={isPending}>
              <RotateCw className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.revert}
            </Button>
          )}
          <Button size="sm" onClick={handleApply} disabled={isPending}>
            <Check className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.done}
          </Button>
        </span>
      </div>

      {/* Slabs */}
      {lots.map((lot) => {
        const errorLabels = inlineErrors.get('__global__') ?? new Set<string>()
        return (
          // biome-ignore lint/a11y/useKeyWithClickEvents: click-away pattern (placements/remnant stopPropagation); inspector has its own close button + Escape key handling lives at the page-level
          <div key={lot.id} onClick={() => setMode({ kind: 'none' })}>
            <SlabHeader lot={lot} joinedParts={joinedParts} onDelete={handleDeleteSlab} />
            <EditableCutPlanBar
              lot={lot}
              joinedParts={joinedParts}
              selectedLabel={
                mode.kind === 'edit-placement' && mode.lotId === lot.id ? mode.segLabel : null
              }
              onSelectSeg={(label) =>
                setMode({ kind: 'edit-placement', lotId: lot.id, segLabel: label })
              }
              onResize={(label, size) => handleResize(lot.id, label, size)}
              onClickRemnant={(l) => setMode({ kind: 'add-placement', lotId: l.id })}
              onResizeProgress={setResizeFb}
              errorLabels={errorLabels}
            />
          </div>
        )
      })}

      {lots.length === 0 && (
        <div className="rounded-md border border-dashed border-border bg-secondary/20 px-4 py-8 text-center text-sm text-muted-foreground">
          {messages.cutPlan.editor.empty.bar}
        </div>
      )}

      <JoinedSection joinedParts={joinedParts} onDelete={handleDeleteJoin} editing />

      <CutPlanLegend showJoined={joinedParts.length > 0} />

      <CutPlanInspector
        mode={mode}
        lots={lots}
        joinedParts={joinedParts}
        kerf={kerf}
        partOptions={partOptions}
        sourceOptions={sources}
        onChangePart={handleChangePart}
        onChangeSize={handleResize}
        onMove={handleMovePlacement}
        onDelete={handleDeletePlacement}
        onAddPlacement={handleAddPlacement}
        onAddSlab={handleAddSlab}
        onAddJoin={handleAddJoin}
        onClose={() => setMode({ kind: 'none' })}
      />
      <ResizeFeedback fb={resizeFb} />
    </div>
  )
}
