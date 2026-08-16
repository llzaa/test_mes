import { CutterWoDetail } from '@/features/work-orders/components/cutter-wo-detail'
import { WelderWoDetail } from '@/features/work-orders/components/welder-wo-detail'
import { workOrderQuery } from '@/features/work-orders/queries/work-order-detail-query'
import { useSuspenseQuery } from '@tanstack/react-query'

interface WorkOrderDetailPageProps {
  workOrderId: number
}

/**
 * WO Detail page — диспетч за типом наряду.
 *
 * Used by two routes:
 * - project-scoped `/projects/$projectId/_layout/work-orders/$workOrderId`
 *   (renders inside _layout's Shell with activeProjectId = "Поточний проєкт" section)
 * - global `/work-orders/$workOrderId` (renders inside plain Shell — "Документи > Наряди"
 *   sidebar context stays active; matches the other doc editors).
 */
export function WorkOrderDetailPage({ workOrderId }: WorkOrderDetailPageProps) {
  const wo = useSuspenseQuery(workOrderQuery(workOrderId)).data
  if (wo.work_order_type === 'welder') {
    return <WelderWoDetail wo={wo} />
  }
  return <CutterWoDetail wo={wo} />
}
