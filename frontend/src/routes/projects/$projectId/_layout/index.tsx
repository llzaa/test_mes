import { ProjectDashboardPage } from '@/features/projects/pages/project-dashboard-page'
import {
  dashboardDeficitsQuery,
  dashboardMaterialsQuery,
  dashboardWorkOrdersQuery,
} from '@/features/projects/queries/dashboard-query'
import { messages } from '@/lib/i18n/messages'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/projects/$projectId/_layout/')({
  component: ProjectDashboardPage,
  loader: async ({ params, context }) => {
    await Promise.all([
      context.queryClient.ensureQueryData(dashboardMaterialsQuery(params.projectId)),
      context.queryClient.ensureQueryData(dashboardWorkOrdersQuery(params.projectId)),
      context.queryClient.ensureQueryData(dashboardDeficitsQuery(params.projectId)),
    ])
  },
  staticData: { crumb: messages.crumbs.dashboard },
})
