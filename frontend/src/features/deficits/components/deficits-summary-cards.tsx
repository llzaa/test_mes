import type { ScopedTotals } from '@/features/deficits/lib/part-views'
import { KpiCard } from '@/features/projects/components/kpi-card'
import type { Summary } from '@/lib/api/generated/types.ts/summary'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Hammer, Package, TrendingUp } from 'lucide-react'

const M = messages.deficits.summary

/**
 * Coverage decomposition for a (required, made, deficit) triple.
 *
 * `covered` = the part of demand actually satisfied = min(made, required) =
 * required − deficit. `surplus` = everything produced beyond coverage =
 * made − covered — this intentionally folds in off-BOM / over-plan production
 * (the diagnosed data smell) so the headline stays honest: we never show
 * "made > required" as if covering more than 100%.
 */
function coverage(required: number, made: number, deficit: number) {
  const covered = Math.max(0, required - deficit)
  const surplus = Math.max(0, made - covered)
  return { covered, surplus }
}

const ofTotal = (total: number) => M.ofTotal.replace('{total}', formatInteger(total))

const readinessOf = (required: number, deficit: number) =>
  required > 0 ? Math.round(((required - deficit) / required) * 100) : 100

const emphasisOf = (percent: number): 'success' | 'warning' | 'destructive' =>
  percent === 100 ? 'success' : percent >= 50 ? 'warning' : 'destructive'

/**
 * Surplus (muted) + deficit (coloured) sublines for a coverage card. Deficit is
 * the *only* coloured number — `tone` is `destructive` for parts (can't make)
 * and `warning` for assemblies (not assembled yet).
 */
function CoverageFooter({
  surplus,
  deficit,
  tonnes,
  tone = 'destructive',
}: {
  surplus: number
  deficit: number
  tonnes?: string
  tone?: 'destructive' | 'warning'
}) {
  if (surplus <= 0 && deficit <= 0) return null
  const deficitColor = tone === 'warning' ? 'text-status-issued' : 'text-destructive'
  const deficitText =
    tonnes && Number.parseFloat(tonnes) > 0
      ? M.deficitLineWeight.replace('{n}', formatInteger(deficit)).replace('{t}', tonnes)
      : M.deficitLine.replace('{n}', formatInteger(deficit))
  return (
    <>
      {surplus > 0 && (
        <div className="text-xs text-muted-foreground">
          {M.surplus.replace('{n}', formatInteger(surplus))}
        </div>
      )}
      {deficit > 0 && <div className={`text-xs font-medium ${deficitColor}`}>{deficitText}</div>}
    </>
  )
}

interface DeficitsSummaryCardsProps {
  summary: Summary
}

/**
 * 3-card progress summary for the structure view.
 *
 *  1. Readiness % — hero card with a horizontal progress bar.
 *  2. Parts covered: X of Y — `covered`, with surplus (muted) + deficit (red)
 *     sublines and the remaining-deficit tonnage.
 *  3. Assemblies covered: X of Y — same shape, amber deficit (work remaining).
 */
export function DeficitsSummaryCards({ summary }: DeficitsSummaryCardsProps) {
  const partsRequired = summary.total_part_required_units
  const partsDeficit = summary.total_part_deficit_units
  const partsMade = summary.total_part_made_units
  const { covered: partsCovered, surplus: partsSurplus } = coverage(
    partsRequired,
    partsMade,
    partsDeficit,
  )

  const asmRequired = summary.total_assemblies_required_units
  const asmOnStock = summary.total_assemblies_on_stock_units
  const asmBuildable = summary.total_assemblies_buildable_units

  const readinessPercent = readinessOf(partsRequired, partsDeficit)

  const deficitTonnes = Number.parseFloat(summary.total_part_deficit_weight_kg) / 1000
  const tonnesLabel = Number.isFinite(deficitTonnes) ? deficitTonnes.toFixed(1) : '0.0'

  return (
    <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
      <KpiCard
        icon={TrendingUp}
        label={M.readiness}
        value={`${readinessPercent}%`}
        emphasis={emphasisOf(readinessPercent)}
        progress={readinessPercent}
        hint={M.readinessHint}
      />
      <KpiCard
        icon={Package}
        label={M.partsCovered}
        value={`${formatInteger(partsCovered)} ${ofTotal(partsRequired)}`}
        footer={
          <CoverageFooter surplus={partsSurplus} deficit={partsDeficit} tonnes={tonnesLabel} />
        }
      />
      <KpiCard
        icon={Hammer}
        label={M.assembliesOnStock}
        value={`${formatInteger(asmOnStock)} ${ofTotal(asmRequired)}`}
        footer={
          asmBuildable > 0 ? (
            <div className="text-xs text-muted-foreground">
              {M.buildable.replace('{n}', formatInteger(asmBuildable))}
            </div>
          ) : undefined
        }
      />
    </div>
  )
}

interface DeficitsScopedCardsProps {
  totals: ScopedTotals
}

/**
 * 2-card summary for the filtered (material / part) views — same readiness +
 * coverage treatment, scoped to the visible subset rather than the project.
 */
export function DeficitsScopedCards({ totals }: DeficitsScopedCardsProps) {
  const { covered, surplus } = coverage(totals.required, totals.made, totals.deficit)
  const readinessPercent = readinessOf(totals.required, totals.deficit)
  const tonnes = (totals.deficitWeightKg / 1000).toFixed(1)

  return (
    <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
      <KpiCard
        icon={TrendingUp}
        label={M.readiness}
        value={`${readinessPercent}%`}
        emphasis={emphasisOf(readinessPercent)}
        progress={readinessPercent}
        hint={M.readinessHint}
      />
      <KpiCard
        icon={Package}
        label={M.partsCovered}
        value={`${formatInteger(covered)} ${ofTotal(totals.required)}`}
        footer={<CoverageFooter surplus={surplus} deficit={totals.deficit} tonnes={tonnes} />}
      />
    </div>
  )
}
