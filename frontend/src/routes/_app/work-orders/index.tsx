import { requireAuth } from '@/features/auth/guards/require-auth'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { WorkOrdersGlobalListPage } from '@/features/work-orders/pages/work-orders-global-list-page'
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { messages } from '@/lib/i18n/messages'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/_app/work-orders/')({
  beforeLoad: requireAuth,
  loader: ({ context: { queryClient } }) =>
    Promise.all([
      queryClient.ensureQueryData(workOrdersListQuery({ limit: 500, offset: 0 })),
      queryClient.ensureQueryData(projectsListQuery()),
    ]),
  component: WorkOrdersGlobalListPage,
  staticData: { crumb: messages.crumbs.workOrders },
})
