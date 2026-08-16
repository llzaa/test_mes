import { IssueLinesTable } from '@/features/work-orders/components/issue-lines-table'
import { OutputLinesTable } from '@/features/work-orders/components/output-lines-table'
import { TaskLinesTable } from '@/features/work-orders/components/task-lines-table'
import { WoDetailSection } from '@/features/work-orders/components/wo-detail-section'
import { WoGoodsReceiptsSection } from '@/features/work-orders/components/wo-goods-receipts-section'
import { WoHeaderCard } from '@/features/work-orders/components/wo-header-card'
import { WoHeaderTitle } from '@/features/work-orders/components/wo-header-title'
import { WoMaterialIssuesSection } from '@/features/work-orders/components/wo-material-issues-section'
import { WoProductionReportsSection } from '@/features/work-orders/components/wo-production-reports-section'
import { WoStatusRail } from '@/features/work-orders/components/wo-status-rail'
import {
  issueLinesQuery,
  outputLinesQuery,
  taskLinesQuery,
} from '@/features/work-orders/queries/work-order-detail-query'
import type { WoStatus, WoType } from '@/features/work-orders/types'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { CheckCircle2, ClipboardList, Package } from 'lucide-react'

interface WelderWoDetailProps {
  wo: WorkOrderOut
}

/**
 * Welder variant (ADR-0007) — складання вузлів з деталей. Той самий 2-колонковий
 * shell, що й cutter, але БЕЗ оптимізації / плану розкрою / KPI-смуги розкрою.
 * Завдання = вузли; «Заповнити з вузлів» живе всередині `TaskLinesTable`.
 * Видача = деталі (списуються розхідним), випуск = вузли (приходять прихідним).
 */
export function WelderWoDetail({ wo }: WelderWoDetailProps) {
  const issueLines = useSuspenseQuery(issueLinesQuery(wo.id)).data
  const outputLines = useSuspenseQuery(outputLinesQuery(wo.id)).data
  const taskLines = useSuspenseQuery(taskLinesQuery(wo.id)).data
  const status = wo.status as WoStatus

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
          />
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
    </div>
  )
}
