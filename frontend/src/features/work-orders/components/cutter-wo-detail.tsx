import { Button } from '@/components/ui/button'
import { CutPlanEditor } from '@/features/work-orders/components/cut-plan-editor/cut-plan-editor'
import { CutPlanViz } from '@/features/work-orders/components/cut-plan-viz'
import { IssueLinesTable } from '@/features/work-orders/components/issue-lines-table'
import { OptimizeModal } from '@/features/work-orders/components/optimize-modal'
import { OutputLinesTable } from '@/features/work-orders/components/output-lines-table'
import { TaskLinesTable } from '@/features/work-orders/components/task-lines-table'
import { UnpostBeforeEditDialog } from '@/features/work-orders/components/unpost-before-edit-dialog'
import { WoDetailSection } from '@/features/work-orders/components/wo-detail-section'
import { WoGoodsReceiptsSection } from '@/features/work-orders/components/wo-goods-receipts-section'
import { WoHeaderCard } from '@/features/work-orders/components/wo-header-card'
import { WoHeaderTitle } from '@/features/work-orders/components/wo-header-title'
import { WoKpiStrip } from '@/features/work-orders/components/wo-kpi-strip'
import { WoMaterialIssuesSection } from '@/features/work-orders/components/wo-material-issues-section'
import { WoProductionReportsSection } from '@/features/work-orders/components/wo-production-reports-section'
import { WoStatusRail } from '@/features/work-orders/components/wo-status-rail'
import {
  cutPlanLinesQuery,
  cutPlanPlacementsQuery,
  issueLinesQuery,
  outputLinesQuery,
  taskLinesQuery,
} from '@/features/work-orders/queries/work-order-detail-query'
import type { WoStatus, WoType } from '@/features/work-orders/types'
import { buildCutterKpis } from '@/features/work-orders/utils/build-wo-kpis'
import { hydrateEditorState } from '@/features/work-orders/utils/hydrate-editor-state'
import { useAppsBomApiListParts } from '@/lib/api/generated/endpoints'
import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { CutPlanPlacementOut } from '@/lib/api/generated/types.ts/cutPlanPlacementOut'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useQueries, useSuspenseQuery } from '@tanstack/react-query'
import { CheckCircle2, ClipboardList, Package, Pencil, Scissors, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'

interface CutterWoDetailProps {
  wo: WorkOrderOut
}

/**
 * Cutter variant — most data-rich detail page. Same 2-column shell as
 * welder/fitter, plus a cut-plan section with per-line placements
 * (lazy-fetched). The Optimize trigger now lives in the cut-plan
 * section's right slot, where it's contextually closest to the data
 * it modifies.
 */
export function CutterWoDetail({ wo }: CutterWoDetailProps) {
  const issueLines = useSuspenseQuery(issueLinesQuery(wo.id)).data
  const outputLines = useSuspenseQuery(outputLinesQuery(wo.id)).data
  const cutPlanLines = useSuspenseQuery(cutPlanLinesQuery(wo.id)).data
  const taskLines = useSuspenseQuery(taskLinesQuery(wo.id)).data
  const [optimizeOpen, setOptimizeOpen] = useState(false)
  const [editingPlan, setEditingPlan] = useState(false)
  const [unpostDialogOpen, setUnpostDialogOpen] = useState(false)
  const status = wo.status as WoStatus
  const kpis = buildCutterKpis(cutPlanLines, outputLines)

  const handleEditClick = () => {
    if (status === 'posted') {
      setUnpostDialogOpen(true)
    } else {
      setEditingPlan(true)
    }
  }

  // Hydrate editor initial state from server data when editing.
  const placementQueries = useQueries({
    queries: cutPlanLines.map((cpl) => cutPlanPlacementsQuery(cpl.id)),
  })
  const placementsReady = placementQueries.every((q) => q.data !== undefined)
  const kerfMmNum = Number(wo.kerf_mm) || 3
  const editorInitial = useMemo(() => {
    if (!placementsReady) return { lots: [], joinedParts: [] }
    const map = new Map<number, readonly CutPlanPlacementOut[]>(
      cutPlanLines.map((cpl, i) => [cpl.id, placementQueries[i]?.data ?? []]),
    )
    return hydrateEditorState(cutPlanLines, map, taskLines, kerfMmNum)
  }, [placementsReady, cutPlanLines, taskLines, kerfMmNum, placementQueries])

  // Pulse task rows when their quantity changes during plan edit.
  const [pulsedTaskIds, setPulsedTaskIds] = useState<Set<number>>(new Set())
  const prevTaskQtysRef = useRef<Map<number, number>>(new Map())

  useEffect(() => {
    if (!editingPlan) return
    const next = new Set<number>()
    for (const tl of taskLines) {
      const prev = prevTaskQtysRef.current.get(tl.id)
      if (prev !== undefined && prev !== tl.quantity) next.add(tl.id)
      prevTaskQtysRef.current.set(tl.id, tl.quantity)
    }
    if (next.size === 0) return
    setPulsedTaskIds((curr) => new Set([...curr, ...next]))
    const t = setTimeout(() => {
      setPulsedTaskIds((curr) => {
        const filtered = new Set(curr)
        for (const id of next) filtered.delete(id)
        return filtered
      })
    }, 1500)
    return () => clearTimeout(t)
  }, [taskLines, editingPlan])

  // Project parts catalog для inspector picker.
  const partsQuery = useAppsBomApiListParts(wo.project_id, { query: { enabled: editingPlan } })
  const partOptions = useMemo(
    () =>
      (partsQuery.data?.data ?? []).map((p) => ({
        part_id: p.id,
        code: p.code,
        name: p.name,
        material_id: p.material_id,
        length_mm: p.length_mm ?? null,
      })),
    [partsQuery.data],
  )

  return (
    <div className="mx-auto grid max-w-[1280px] grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
      <div className="flex min-w-0 flex-col gap-3">
        <WoHeaderTitle wo={wo} />
        <WoHeaderCard wo={wo} />

        <WoDetailSection
          title={messages.workOrders.sections.taskLines}
          icon={<ClipboardList className="size-3.5" aria-hidden />}
          hint={`${taskLines.length} ${taskLines.length === 1 ? 'операція' : 'операцій'}`}
        >
          <TaskLinesTable
            lines={taskLines}
            workOrderId={wo.id}
            woStatus={status}
            woType={wo.work_order_type as WoType}
            projectId={wo.project_id}
            pulsedIds={pulsedTaskIds}
          />
        </WoDetailSection>

        <WoKpiStrip items={kpis} />

        <WoDetailSection
          title={messages.workOrders.sections.cutPlan}
          icon={<Scissors className="size-3.5" aria-hidden />}
          hint={
            cutPlanLines.length === 0
              ? messages.workOrders.lineEmpty.cutPlan
              : `${cutPlanLines.length} ${cutPlanLines.length === 1 ? 'хлист' : 'хлистів'}`
          }
          right={
            status === 'draft' && !editingPlan ? (
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={handleEditClick}
                  data-testid="cutter-edit-trigger"
                >
                  <Pencil className="mr-1 size-3.5" aria-hidden />
                  {messages.cutPlan.editor.buttons.edit}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setOptimizeOpen(true)}
                  data-testid="cutter-optimize-trigger"
                >
                  <Sparkles className="mr-1 size-3.5" aria-hidden />
                  {messages.workOrders.actions.optimize}
                </Button>
              </div>
            ) : status === 'posted' && !editingPlan ? (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={handleEditClick}
                data-testid="cutter-edit-trigger"
              >
                <Pencil className="mr-1 size-3.5" aria-hidden />
                {messages.cutPlan.editor.buttons.edit}
              </Button>
            ) : null
          }
        >
          {editingPlan ? (
            <CutPlanEditor
              workOrderId={wo.id}
              initialLots={editorInitial.lots}
              initialJoinedParts={editorInitial.joinedParts}
              initialKerfMm={kerfMmNum}
              partOptions={partOptions}
              onCommit={() => setEditingPlan(false)}
              onCancel={() => setEditingPlan(false)}
            />
          ) : cutPlanLines.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">
              {messages.workOrders.lineEmpty.cutPlan}
            </p>
          ) : (
            <div className="flex flex-col gap-3 p-3" data-slot="cut-plan-list">
              {cutPlanLines.map((line) => (
                <CutPlanLineRow key={line.id} line={line} />
              ))}
            </div>
          )}
        </WoDetailSection>

        <WoDetailSection
          title={messages.workOrders.sections.issueLines}
          icon={<Package className="size-3.5" aria-hidden />}
          hint={`${issueLines.length} позицій`}
        >
          <IssueLinesTable
            lines={issueLines}
            woType={wo.work_order_type as WoType}
            projectId={wo.project_id}
          />
        </WoDetailSection>

        <WoDetailSection
          title={messages.workOrders.sections.outputLines}
          icon={<CheckCircle2 className="size-3.5" aria-hidden />}
          hint={`${outputLines.length} позицій`}
        >
          <OutputLinesTable lines={outputLines} workOrderId={wo.id} woStatus={status} />
        </WoDetailSection>

        <WoMaterialIssuesSection projectId={wo.project_id} workOrderId={wo.id} woStatus={status} />
        <WoProductionReportsSection
          projectId={wo.project_id}
          workOrderId={wo.id}
          woStatus={status}
        />
        <WoGoodsReceiptsSection workOrderId={wo.id} />
      </div>
      <WoStatusRail wo={wo} />

      <OptimizeModal
        open={optimizeOpen}
        onOpenChange={setOptimizeOpen}
        workOrderId={wo.id}
        woNumber={wo.number}
        currentParams={{
          kerf_mm: wo.kerf_mm,
          remnant_threshold_mm: wo.remnant_threshold_mm,
          allow_join_from_two: wo.allow_join_from_two,
        }}
      />

      <UnpostBeforeEditDialog
        open={unpostDialogOpen}
        onOpenChange={setUnpostDialogOpen}
        workOrderId={wo.id}
        onUnposted={() => setEditingPlan(true)}
      />
    </div>
  )
}

function CutPlanLineRow({ line }: { line: CutPlanLineOut }) {
  const placements = useSuspenseQuery(cutPlanPlacementsQuery(line.id)).data
  return (
    <div
      className="rounded-md border border-border bg-card p-3"
      data-slot="cut-plan-row"
      data-cut-plan-line-id={line.id}
    >
      <div className="mb-2 flex items-center justify-between font-mono text-xs text-muted-foreground">
        <span>
          {messages.workOrders.cutPlanLineLabel} #{line.source_material_stock_item_id} ·{' '}
          {formatInteger(line.source_length_mm)} {messages.workOrders.cutPlanLineUnit}
        </span>
      </div>
      <CutPlanViz line={line} placements={placements} variant="full" />
    </div>
  )
}
