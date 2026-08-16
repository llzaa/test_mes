import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { nomenclatureTreeQuery } from '@/features/bom/queries/nomenclature-tree-query'
import { useFillFromAssemblies } from '@/features/work-orders/hooks/use-fill-from-assemblies'
import { assembliesAvailabilityQuery } from '@/features/work-orders/queries/availability-query'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'

interface AssemblyAutoFillDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  projectId: number
  /** Чи має наряд уже завдання — для попередження про повну заміну. */
  hasExistingTaskLines: boolean
}

interface AssemblyRow {
  assembly_id: number
  code: string
  name: string
  parts_count: number
  has_subassembly: boolean
  /** null → невідомо/вкладений BOM; інакше — скільки одиниць можна зібрати. */
  max_buildable: number | null
}

interface PreviewPart {
  part_id: number
  name: string
  code: string
  quantity: number
}

const m = messages.workOrders.assemblyAutoFill

export function AssemblyAutoFillDialog({
  open,
  onOpenChange,
  workOrderId,
  projectId,
  hasExistingTaskLines,
}: AssemblyAutoFillDialogProps) {
  const treeQ = useQuery(nomenclatureTreeQuery(projectId))
  const availQ = useQuery(assembliesAvailabilityQuery(projectId, workOrderId))

  // Кошик: assembly_id → кількість одиниць до складання. Завжди стартує
  // порожнім — fill робить повну заміну (рішення користувача).
  const [cart, setCart] = useState<ReadonlyMap<number, number>>(() => new Map())
  const [search, setSearch] = useState('')

  const mutation = useFillFromAssemblies(workOrderId)

  useEffect(() => {
    if (!open) {
      setCart(new Map())
      setSearch('')
    }
  }, [open])

  const maxBuildableById = useMemo(() => {
    const map = new Map<number, number | null>()
    for (const a of availQ.data ?? []) map.set(a.assembly_id, a.max_buildable)
    return map
  }, [availQ.data])

  /** Дерево → плоскі довідники для одно-рівневого розкладу BOM. */
  const partsById = useMemo(() => {
    const map = new Map<number, { code: string; name: string }>()
    for (const p of treeQ.data?.parts ?? []) map.set(p.id, { code: p.code, name: p.name })
    return map
  }, [treeQ.data])

  const allAssemblyRows: AssemblyRow[] = useMemo(() => {
    const rows: AssemblyRow[] = []
    for (const a of treeQ.data?.assemblies ?? []) {
      let partsCount = 0
      let hasSub = false
      for (const comp of a.components) {
        if (comp.component_kind === 'ASM') hasSub = true
        else partsCount += 1
      }
      rows.push({
        assembly_id: a.id,
        code: a.code,
        name: a.name,
        parts_count: partsCount,
        has_subassembly: hasSub,
        max_buildable: maxBuildableById.get(a.id) ?? null,
      })
    }
    rows.sort((x, y) => x.code.localeCompare(y.code))
    return rows
  }, [treeQ.data, maxBuildableById])

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return allAssemblyRows
    return allAssemblyRows.filter(
      (r) => r.code.toLowerCase().includes(q) || r.name.toLowerCase().includes(q),
    )
  }, [allAssemblyRows, search])

  /** Розклад обраних вузлів (один рівень) + групування спільних деталей —
   *  точно як backend `fill_from_assemblies`. */
  const previewParts: PreviewPart[] = useMemo(() => {
    if (cart.size === 0) return []
    const assembliesById = new Map(treeQ.data?.assemblies?.map((a) => [a.id, a]) ?? [])
    const partQty = new Map<number, number>()
    for (const [assemblyId, units] of cart) {
      const asm = assembliesById.get(assemblyId)
      if (!asm) continue
      for (const comp of asm.components) {
        if (comp.component_kind !== 'DET') continue
        partQty.set(
          comp.component_id,
          (partQty.get(comp.component_id) ?? 0) + comp.quantity * units,
        )
      }
    }
    const result: PreviewPart[] = []
    for (const [partId, quantity] of partQty) {
      const meta = partsById.get(partId)
      result.push({
        part_id: partId,
        name: meta?.name ?? `#${partId}`,
        code: meta?.code ?? '',
        quantity,
      })
    }
    result.sort((a, b) => a.name.localeCompare(b.name))
    return result
  }, [cart, treeQ.data, partsById])

  const toggleAssembly = (row: AssemblyRow) => {
    if (row.has_subassembly) return // під-вузли не можна (наряд складає лише з деталей)
    setCart((prev) => {
      const next = new Map(prev)
      if (next.has(row.assembly_id)) next.delete(row.assembly_id)
      else next.set(row.assembly_id, 1)
      return next
    })
  }

  const setQty = (assemblyId: number, qty: number) => {
    setCart((prev) => {
      const next = new Map(prev)
      next.set(assemblyId, Math.max(1, Math.floor(qty) || 1))
      return next
    })
  }

  const removeFromCart = (assemblyId: number) => {
    setCart((prev) => {
      const next = new Map(prev)
      next.delete(assemblyId)
      return next
    })
  }

  const rowByAssemblyId = useMemo(
    () => new Map(allAssemblyRows.map((r) => [r.assembly_id, r])),
    [allAssemblyRows],
  )

  const canSubmit = cart.size > 0 && !mutation.isPending

  const handleSubmit = async () => {
    if (cart.size === 0) return
    const assemblies = [...cart].map(([assembly_id, quantity]) => ({ assembly_id, quantity }))
    try {
      await mutation.mutateAsync({ workOrderId, data: { assemblies } })
      onOpenChange(false)
    } catch {
      /* error toast already surfaced by hook */
    }
  }

  const buildableText = (row: AssemblyRow): string => {
    if (row.has_subassembly) return m.buildableNested
    if (row.max_buildable == null) return m.buildableUnknown
    return String(row.max_buildable)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="flex max-h-[90vh] w-[min(96vw,1240px)] flex-col gap-3 p-4 sm:max-w-none"
        showCloseButton={false}
      >
        <DialogHeader className="flex flex-row items-center justify-between gap-2 pr-1">
          <DialogTitle className="text-base">{m.dialogTitle}</DialogTitle>
          <DialogDescription className="sr-only">{m.dialogTitle}</DialogDescription>
        </DialogHeader>

        {hasExistingTaskLines && (
          <p
            className="rounded-md border border-status-draft-bg bg-status-draft-bg/40 px-3 py-2 text-xs text-status-draft"
            data-testid="assembly-autofill-replace-warning"
          >
            {m.replaceWarning}
          </p>
        )}

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 md:grid-cols-2">
          {/* ─── LEFT: assemblies table ─── */}
          <div className="flex min-h-0 min-w-0 flex-col gap-2 rounded-md border border-border bg-bg-card p-3">
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={m.search}
              className="h-8"
              data-testid="assembly-autofill-search"
            />
            <div className="min-h-0 flex-1 overflow-auto rounded border border-border">
              <Table className="text-xs">
                <TableHeader className="sticky top-0 z-10 bg-bg-card shadow-[0_1px_0_var(--color-border)]">
                  <TableRow>
                    <TableHead className="h-9 px-2">{m.columns.assembly}</TableHead>
                    <TableHead className="h-9 w-[72px] px-2 text-right">
                      {m.columns.partsCount}
                    </TableHead>
                    <TableHead className="h-9 w-[110px] px-2 text-right">
                      {m.columns.buildable}
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredRows.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={3} className="py-6 text-center text-muted-foreground">
                        {m.noAssemblies}
                      </TableCell>
                    </TableRow>
                  ) : (
                    filteredRows.map((row) => {
                      const inCart = cart.has(row.assembly_id)
                      const disabled = row.has_subassembly
                      return (
                        <TableRow
                          key={row.assembly_id}
                          data-selected={inCart}
                          data-testid={`assembly-autofill-row-${row.assembly_id}`}
                          aria-disabled={disabled || undefined}
                          onClick={() => toggleAssembly(row)}
                          className={cn(
                            'cursor-pointer',
                            inCart && 'bg-accent',
                            disabled && 'cursor-not-allowed opacity-60',
                          )}
                        >
                          <TableCell className="min-w-0 px-2 py-1.5">
                            <div className="flex flex-col">
                              <div className="flex items-center gap-1.5">
                                <span className="truncate font-medium">{row.name}</span>
                                {row.has_subassembly && (
                                  <TooltipProvider>
                                    <Tooltip>
                                      <TooltipTrigger asChild>
                                        <Badge
                                          variant="outline"
                                          className="shrink-0 cursor-help text-[10px]"
                                          data-testid={`assembly-autofill-sub-badge-${row.assembly_id}`}
                                        >
                                          {m.subassemblyBadge}
                                        </Badge>
                                      </TooltipTrigger>
                                      <TooltipContent className="max-w-[280px]">
                                        {m.subassemblyHint}
                                      </TooltipContent>
                                    </Tooltip>
                                  </TooltipProvider>
                                )}
                              </div>
                              <span className="truncate font-mono text-[10px] text-muted-foreground">
                                {row.code}
                              </span>
                            </div>
                          </TableCell>
                          <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                            {row.parts_count}
                          </TableCell>
                          <TableCell
                            className={cn(
                              'px-2 py-1.5 text-right font-mono tabular-nums',
                              !row.has_subassembly && row.max_buildable === 0 && 'text-destructive',
                            )}
                          >
                            {buildableText(row)}
                          </TableCell>
                        </TableRow>
                      )
                    })
                  )}
                </TableBody>
              </Table>
            </div>
          </div>

          {/* ─── RIGHT: cart + grouped-parts preview ─── */}
          <div className="flex min-h-0 min-w-0 flex-col gap-3">
            {/* cart */}
            <div className="flex min-h-0 flex-1 flex-col gap-2 rounded-md border border-border bg-bg-card p-3">
              <div className="text-sm font-medium">{m.cartHeading}</div>
              {cart.size === 0 ? (
                <div className="grid flex-1 min-h-[120px] place-items-center rounded border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
                  {m.cartEmpty}
                </div>
              ) : (
                <div className="min-h-0 flex-1 overflow-auto rounded border border-border">
                  <Table className="text-xs">
                    <TableHeader className="sticky top-0 z-10 bg-bg-card shadow-[0_1px_0_var(--color-border)]">
                      <TableRow>
                        <TableHead className="h-9 px-2">{m.cartColumns.assembly}</TableHead>
                        <TableHead className="h-9 w-[120px] px-2 text-right">
                          {m.cartColumns.qty}
                        </TableHead>
                        <TableHead className="h-9 w-9 px-2" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {[...cart].map(([assemblyId, qty]) => {
                        const row = rowByAssemblyId.get(assemblyId)
                        return (
                          <TableRow
                            key={assemblyId}
                            data-testid={`assembly-autofill-cart-${assemblyId}`}
                          >
                            <TableCell className="min-w-0 px-2 py-1.5">
                              <div className="flex flex-col">
                                <span className="truncate font-medium">
                                  {row?.name ?? assemblyId}
                                </span>
                                <span className="truncate font-mono text-[10px] text-muted-foreground">
                                  {row?.code}
                                  {row && row.max_buildable != null && (
                                    <> · {m.maxBuildableHint(row.max_buildable)}</>
                                  )}
                                </span>
                              </div>
                            </TableCell>
                            <TableCell className="px-2 py-1.5 text-right">
                              <Input
                                type="number"
                                min={1}
                                value={qty}
                                onChange={(e) => setQty(assemblyId, Number(e.target.value))}
                                className="h-7 w-[88px] text-right font-mono tabular-nums"
                                aria-label={m.qtyLabel}
                                data-testid={`assembly-autofill-qty-${assemblyId}`}
                              />
                            </TableCell>
                            <TableCell className="px-2 py-1.5">
                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                className="size-7"
                                onClick={() => removeFromCart(assemblyId)}
                                aria-label={messages.common.delete}
                                data-testid={`assembly-autofill-remove-${assemblyId}`}
                              >
                                <X className="size-4" />
                              </Button>
                            </TableCell>
                          </TableRow>
                        )
                      })}
                    </TableBody>
                  </Table>
                </div>
              )}
            </div>

            {/* grouped parts preview */}
            <div className="flex min-h-0 flex-1 flex-col gap-2 rounded-md border border-border bg-bg-card p-3">
              <div className="text-sm font-medium">{m.previewHeading}</div>
              {previewParts.length === 0 ? (
                <div className="grid flex-1 min-h-[120px] place-items-center rounded border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
                  {m.previewEmpty}
                </div>
              ) : (
                <div className="min-h-0 flex-1 overflow-auto rounded border border-border">
                  <Table className="text-xs">
                    <TableHeader className="sticky top-0 z-10 bg-bg-card shadow-[0_1px_0_var(--color-border)]">
                      <TableRow>
                        <TableHead className="h-9 px-2">{m.previewColumns.name}</TableHead>
                        <TableHead className="h-9 w-[80px] px-2 text-right">
                          {m.previewColumns.qty}
                        </TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {previewParts.map((p) => (
                        <TableRow
                          key={p.part_id}
                          data-testid={`assembly-autofill-preview-${p.part_id}`}
                        >
                          <TableCell className="min-w-0 px-2 py-1.5">
                            <div className="flex flex-col">
                              <span className="truncate">{p.name}</span>
                              <span className="truncate font-mono text-[10px] text-muted-foreground">
                                {p.code}
                              </span>
                            </div>
                          </TableCell>
                          <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                            {p.quantity}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </div>
          </div>
        </div>

        <DialogFooter className="mt-1">
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={mutation.isPending}
          >
            {m.cancel}
          </Button>
          <Button
            type="button"
            onClick={handleSubmit}
            disabled={!canSubmit}
            data-testid="assembly-autofill-submit"
          >
            {mutation.isPending ? m.submitting : m.submit(cart.size)}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
