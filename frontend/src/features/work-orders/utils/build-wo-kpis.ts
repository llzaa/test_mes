import type { WoKpiItem } from '@/features/work-orders/components/wo-kpi-strip'
import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { IssueLineOut } from '@/lib/api/generated/types.ts/issueLineOut'
import type { OutputLineOut } from '@/lib/api/generated/types.ts/outputLineOut'
import type { TaskLineOut } from '@/lib/api/generated/types.ts/taskLineOut'
import { formatInteger, formatNumber } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'

/**
 * KPI builders for the WO detail page.
 *
 * Cutter shows physical metrics derived from the cut plan + outputs:
 *   - кількість хлистів (унікальних source MSI)
 *   - сумарна довжина розкладок (segment_length_mm)
 *   - корисний вихід (segment_length / source_length)
 *   - відхід (scrap_length / source_length)
 *   - залишок (remnant_length / source_length)
 *
 * Welder/Fitter shows operational metrics from tasks + lines:
 *   - кількість задач
 *   - сумарна нормогодина (sum qty * norm_hours_per_unit)
 *   - кількість issued ліній + total qty
 *   - кількість output ліній + total qty
 */

export function buildCutterKpis(
  cutPlanLines: readonly CutPlanLineOut[],
  outputLines: readonly OutputLineOut[],
): WoKpiItem[] {
  const stocks = new Set(cutPlanLines.map((l) => l.source_material_stock_item_id)).size
  const totalSource = cutPlanLines.reduce((acc, l) => acc + l.source_length_mm, 0)
  const totalSegments = cutPlanLines.reduce((acc, l) => acc + l.segment_length_mm, 0)
  const totalScrap = cutPlanLines.reduce((acc, l) => acc + (l.scrap_length_mm ?? 0), 0)
  const totalRemnant = cutPlanLines.reduce((acc, l) => acc + (l.remnant_length_mm ?? 0), 0)
  const placements = outputLines.reduce((acc, l) => acc + l.quantity, 0)

  const yieldPct = totalSource > 0 ? (totalSegments / totalSource) * 100 : 0
  const scrapPct = totalSource > 0 ? (totalScrap / totalSource) * 100 : 0
  const remnantPct = totalSource > 0 ? (totalRemnant / totalSource) * 100 : 0

  return [
    {
      label: messages.workOrders.kpi.stocks,
      value: formatInteger(stocks),
      sub: totalSource > 0 ? `Σ ${formatInteger(totalSource)} мм` : null,
    },
    {
      label: messages.workOrders.kpi.placements,
      value: formatInteger(placements),
      sub: messages.workOrders.kpi.placementsSub,
    },
    {
      label: messages.workOrders.kpi.yield,
      value: `${formatNumber(yieldPct, 0)}%`,
      sub: totalSegments > 0 ? `${formatInteger(totalSegments)} мм` : null,
      tone: yieldPct >= 75 ? 'positive' : yieldPct >= 50 ? 'warning' : 'negative',
    },
    {
      label: messages.workOrders.kpi.scrap,
      value: `${formatNumber(scrapPct, 1)}%`,
      sub: totalScrap > 0 ? `${formatInteger(totalScrap)} мм` : null,
      tone: scrapPct > 5 ? 'warning' : 'default',
    },
    {
      label: messages.workOrders.kpi.remnant,
      value: `${formatNumber(remnantPct, 1)}%`,
      sub: totalRemnant > 0 ? `${formatInteger(totalRemnant)} мм` : null,
    },
  ]
}

export function buildNonCutterKpis(
  taskLines: readonly TaskLineOut[],
  issueLines: readonly IssueLineOut[],
  outputLines: readonly OutputLineOut[],
): WoKpiItem[] {
  const tasksCount = taskLines.length
  const plannedHours = taskLines.reduce((acc, t) => {
    const norm = Number.parseFloat(t.norm_hours_per_unit ?? '0') || 0
    return acc + t.quantity * norm
  }, 0)
  const issuedTotal = issueLines.reduce((acc, l) => acc + (l.actual_quantity ?? 0), 0)
  const outputTotal = outputLines.reduce((acc, l) => acc + (l.actual_quantity ?? 0), 0)

  return [
    {
      label: messages.workOrders.kpi.tasks,
      value: formatInteger(tasksCount),
    },
    {
      label: messages.workOrders.kpi.plannedHours,
      value: formatNumber(plannedHours, 1),
    },
    {
      label: messages.workOrders.kpi.issued,
      value: formatInteger(issuedTotal),
      sub: `${issueLines.length} поз.`,
    },
    {
      label: messages.workOrders.kpi.output,
      value: formatInteger(outputTotal),
      sub: `${outputLines.length} поз.`,
    },
  ]
}
