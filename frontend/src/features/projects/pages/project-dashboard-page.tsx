import { PageHeader } from '@/components/layout/page-header'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/projects/$projectId/_layout/index'
import { useSuspenseQuery } from '@tanstack/react-query'
import { AlertTriangle, Layers, Package, Wrench } from 'lucide-react'
import { KpiCard } from '../components/kpi-card'
import {
  dashboardDeficitsQuery,
  dashboardMaterialsQuery,
  dashboardWorkOrdersQuery,
} from '../queries/dashboard-query'

export function ProjectDashboardPage() {
  const { projectId } = Route.useParams()

  // Three parallel Suspense queries — loader prefetches them; useSuspenseQuery
  // reads from cache without re-fetching.
  const materials = useSuspenseQuery(dashboardMaterialsQuery(projectId)).data
  const workOrders = useSuspenseQuery(dashboardWorkOrdersQuery(projectId)).data
  const deficits = useSuspenseQuery(dashboardDeficitsQuery(projectId)).data

  const materialsCount = materials.length
  const workOrdersTotal = workOrders.total
  const partsWithDeficit = deficits.summary.parts_with_deficit
  const distinctAssemblies = deficits.summary.distinct_assemblies_required

  return (
    <>
      <PageHeader
        title={messages.nav.dashboard}
        subtitle={messages.projects.dashboard.subtitle.replace('{id}', String(projectId))}
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          icon={Package}
          label={messages.projects.dashboard.materialsBom}
          value={formatInteger(materialsCount)}
        />
        <KpiCard
          icon={Wrench}
          label={messages.nav.workOrders}
          value={formatInteger(workOrdersTotal)}
        />
        <KpiCard
          icon={AlertTriangle}
          label={messages.nav.deficits}
          value={formatInteger(partsWithDeficit)}
          emphasis={partsWithDeficit > 0 ? 'destructive' : 'default'}
          hint={
            partsWithDeficit > 0
              ? messages.projects.dashboard.deficitsHint
              : messages.projects.dashboard.deficitsFree
          }
        />
        <KpiCard
          icon={Layers}
          label={messages.projects.dashboard.assemblies}
          value={formatInteger(distinctAssemblies)}
        />
      </div>
    </>
  )
}
