/**
 * Inspector forms — 4 modes rendered у bottom toolbar:
 *   - AddPlacementForm — when clicking on remnant
 *   - EditPlacementForm — when clicking on existing placement
 *   - AddSlabForm — when «+ Додати джерело» pressed
 *   - AddJoinForm — when «+ Об'єднати залишки» pressed
 *
 * Each form is a self-contained controlled component з local draft state.
 * Confirm calls back to parent з validated payload; cancel — closes.
 *
 * Forms keep visual parity з prototype (CutPlanEditor.jsx) but use
 * shadcn/ui primitives (Button, Input, Select, Label) — no inline styles.
 */
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Flame, Package, Plus, Trash } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { SourceOption } from '../../queries/material-sources-query'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import { availableRemnant } from '../../utils/cut-plan-math'

export interface PartOption {
  part_id: number
  code: string
  name: string
  material_id: number
  length_mm: number | null
}

// ─── AddPlacementForm ────────────────────────────────────────────────
export function AddPlacementForm({
  lot,
  joinedParts,
  kerf,
  partOptions,
  onCancel,
  onConfirm,
}: {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  kerf: number
  partOptions: readonly PartOption[]
  onCancel: () => void
  onConfirm: (partId: number, sizeMm: number) => void
}) {
  const remnant = availableRemnant(lot, joinedParts)
  const maxSize = Math.max(0, remnant - kerf)
  const [size, setSize] = useState(Math.min(1000, Math.max(100, maxSize)))
  const [partId, setPartId] = useState<number | null>(null)
  const canAdd = partId !== null && size >= 50 && size <= maxSize
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {lot.id} · додати в залишок
      </span>
      <span className="font-mono text-[11px] text-muted-foreground">
        доступно {formatInteger(maxSize)} мм {kerf > 0 && `(з керфом ${kerf} мм)`}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.part}
      </Label>
      <div className="min-w-60">
        <Select onValueChange={(v) => setPartId(Number(v))} value={partId?.toString() ?? ''}>
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue placeholder="Оберіть деталь…" />
          </SelectTrigger>
          <SelectContent>
            {partOptions.map((p) => (
              <SelectItem key={p.part_id} value={p.part_id.toString()}>
                <span className="font-mono text-primary">{p.code}</span> {p.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.length}
      </Label>
      <Input
        type="number"
        value={size}
        onChange={(e) => setSize(Math.min(maxSize, Math.max(50, Number(e.target.value) || 0)))}
        step={10}
        min={50}
        max={maxSize}
        className="h-8 w-24 font-mono"
      />
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button
          size="sm"
          onClick={() => partId !== null && onConfirm(partId, size)}
          disabled={!canAdd}
        >
          <Plus className="mr-1 size-3" /> {messages.cutPlan.editor.buttons.addPlacement}
        </Button>
      </span>
    </div>
  )
}

// ─── EditPlacementForm ───────────────────────────────────────────────
export function EditPlacementForm({
  lot,
  seg,
  idx,
  placementsLength,
  maxSize,
  partOptions,
  onChangePart,
  onChangeSize,
  onMove,
  onDelete,
  onClose,
}: {
  lot: EditableLot
  seg: PlacementSegment
  idx: number
  placementsLength: number
  maxSize: number
  partOptions: readonly PartOption[]
  onChangePart: (partId: number) => void
  onChangeSize: (sizeMm: number) => void
  onMove: (dir: -1 | 1) => void
  onDelete: () => void
  onClose: () => void
}) {
  const [size, setSize] = useState(seg.size)
  // Resync local draft when the selected placement changes (different seg → reset).
  // We key on seg.label (stable per placement) to catch selection changes even
  // when two placements share the same size.
  // biome-ignore lint/correctness/useExhaustiveDependencies: seg.label tracks selection identity
  useEffect(() => {
    setSize(seg.size)
  }, [seg.label, seg.size])
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {lot.id} · {seg.label}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.part}
      </Label>
      <div className="min-w-60">
        <Select onValueChange={(v) => onChangePart(Number(v))} value={seg.partId.toString()}>
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {partOptions.map((p) => (
              <SelectItem key={p.part_id} value={p.part_id.toString()}>
                <span className="font-mono text-primary">{p.code}</span> {p.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.length}
      </Label>
      <Input
        type="number"
        value={size}
        onChange={(e) => {
          const clamped = Math.min(maxSize, Math.max(50, Number(e.target.value) || 0))
          setSize(clamped)
          onChangeSize(clamped)
        }}
        step={10}
        min={50}
        max={maxSize}
        className="h-8 w-24 font-mono"
      />
      <div className="inline-flex gap-0.5 rounded-md border border-border bg-secondary/40">
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          disabled={idx <= 0}
          onClick={() => onMove(-1)}
          title="Зрушити лівіше"
        >
          ←
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          disabled={idx >= placementsLength - 1}
          onClick={() => onMove(1)}
          title="Зрушити правіше"
        >
          →
        </Button>
      </div>
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onDelete}>
          <Trash className="mr-1 size-3" /> Видалити
        </Button>
        <Button size="sm" variant="ghost" onClick={onClose}>
          {messages.cutPlan.editor.buttons.done}
        </Button>
      </span>
    </div>
  )
}

// ─── AddSlabForm ─────────────────────────────────────────────────────
export function AddSlabForm({
  sourceOptions,
  onCancel,
  onConfirm,
}: {
  sourceOptions: readonly SourceOption[]
  onCancel: () => void
  onConfirm: (option: SourceOption) => void
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selected = sourceOptions.find((s) => `${s.kind}:${s.source_id}` === selectedId)
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
        {messages.cutPlan.editor.buttons.addSource}
      </span>
      <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {messages.cutPlan.editor.labels.source}
      </Label>
      <div className="min-w-72">
        <Select onValueChange={setSelectedId} value={selectedId ?? ''}>
          <SelectTrigger className="h-8">
            <Package className="mr-1 size-3" />
            <SelectValue placeholder="Оберіть джерело зі складу…" />
          </SelectTrigger>
          <SelectContent>
            {sourceOptions.map((opt) => (
              <SelectItem
                key={`${opt.kind}:${opt.source_id}`}
                value={`${opt.kind}:${opt.source_id}`}
                disabled={opt.available <= 0}
              >
                <span className="font-mono text-primary">{opt.material_code}</span> {opt.length_mm}
                мм · {opt.kind === 'lot' ? `${opt.available} шт.` : 'обрізок'}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <span className="ml-auto flex gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button size="sm" onClick={() => selected && onConfirm(selected)} disabled={!selected}>
          <Plus className="mr-1 size-3" /> Додати
        </Button>
      </span>
    </div>
  )
}

// ─── AddJoinForm ─────────────────────────────────────────────────────
export function AddJoinForm({
  lots,
  joinedParts,
  partOptions,
  onCancel,
  onConfirm,
}: {
  lots: readonly EditableLot[]
  joinedParts: readonly JoinedPart[]
  partOptions: readonly PartOption[]
  onCancel: () => void
  onConfirm: (partId: number, pieces: { fromLot: string; size: number }[]) => void
}) {
  const [partId, setPartId] = useState<number | null>(null)
  const [pieces, setPieces] = useState<{ key: string; fromLot: string; size: number }[]>([
    { key: 'piece-a', fromLot: '', size: 500 },
    { key: 'piece-b', fromLot: '', size: 500 },
  ])
  const total = pieces.reduce((s, p) => s + p.size, 0)
  const valid =
    partId !== null &&
    pieces.length === 2 &&
    pieces.every((p) => p.fromLot && p.size >= 50) &&
    total >= 100

  const setPiece = (i: number, patch: Partial<(typeof pieces)[number]>) =>
    setPieces((p) => p.map((x, j) => (j === i ? { ...x, ...patch } : x)))

  return (
    <div className="flex flex-col gap-3 border-t border-primary bg-primary/5 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 font-mono text-[11px] font-semibold text-primary">
          <Flame className="mr-1 inline size-3" />
          {messages.cutPlan.editor.buttons.addJoin}
        </span>
        <Label className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {messages.cutPlan.editor.labels.part}
        </Label>
        <div className="min-w-60">
          <Select onValueChange={(v) => setPartId(Number(v))} value={partId?.toString() ?? ''}>
            <SelectTrigger className="h-8">
              <SelectValue placeholder="Деталь яку зварюємо…" />
            </SelectTrigger>
            <SelectContent>
              {partOptions.map((p) => (
                <SelectItem key={p.part_id} value={p.part_id.toString()}>
                  <span className="font-mono text-primary">{p.code}</span> {p.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <span className="font-mono text-[11.5px] text-muted-foreground">
          Σ = <span className="font-bold text-primary">{formatInteger(total)}</span> мм
        </span>
      </div>
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto_auto] items-center gap-x-3 gap-y-1.5">
        {pieces.map((p, i) => {
          const lot = lots.find((l) => l.id === p.fromLot)
          const avail = lot ? availableRemnant(lot, joinedParts) : 0
          return (
            <div key={p.key} className="contents">
              <span className="font-mono text-[11px] text-muted-foreground">#{i + 1}</span>
              <Select onValueChange={(v) => setPiece(i, { fromLot: v })} value={p.fromLot}>
                <SelectTrigger className="h-8">
                  <SelectValue placeholder="Хлист-джерело…" />
                </SelectTrigger>
                <SelectContent>
                  {lots.map((l) => {
                    const a = availableRemnant(l, joinedParts)
                    return (
                      <SelectItem key={l.id} value={l.id} disabled={a <= 50}>
                        {l.id} · залишок {formatInteger(a)} мм
                      </SelectItem>
                    )
                  })}
                </SelectContent>
              </Select>
              <Input
                type="number"
                value={p.size}
                onChange={(e) => setPiece(i, { size: Math.max(50, Number(e.target.value) || 0) })}
                step={10}
                min={50}
                className="h-8 w-24 font-mono"
              />
              <span className="text-[10.5px] text-destructive">
                {p.size > avail ? `у ${p.fromLot} лише ${formatInteger(avail)} мм` : ''}
              </span>
            </div>
          )
        })}
      </div>
      <div className="flex items-center justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {messages.cutPlan.editor.buttons.cancel}
        </Button>
        <Button
          size="sm"
          onClick={() =>
            partId !== null &&
            onConfirm(
              partId,
              pieces.map(({ fromLot, size }) => ({ fromLot, size })),
            )
          }
          disabled={!valid}
        >
          <Flame className="mr-1 size-3" /> Зварити деталь
        </Button>
      </div>
    </div>
  )
}
