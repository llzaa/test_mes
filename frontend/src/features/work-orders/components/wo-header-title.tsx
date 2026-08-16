import { projectQuery } from '@/features/projects/queries/projects-query'
import { WoStatusBadge } from '@/features/work-orders/components/wo-status-badge'
import { WoTypePill } from '@/features/work-orders/components/wo-type-pill'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronLeft } from 'lucide-react'

/**
 * WO detail page header — MES Design System parity:
 *   - Big monospace WO number in brand lime (`text-2xl text-accent`,
 *     §2.1 brand-coloured ID treatment)
 *   - Status pill + type pill alongside
 *   - Sub-line below: «Проєкт · Видано dd.MM.yyyy HH:mm» (mono ts)
 *   - Back-to-list link above
 *
 * Project name is fetched non-blocking — the title still renders if the
 * query is in flight (we just hide the project chip until it resolves).
 */
interface WoHeaderTitleProps {
  wo: WorkOrderOut
}

export function WoHeaderTitle({ wo }: WoHeaderTitleProps) {
  const project = useQuery({ ...projectQuery(wo.project_id), staleTime: 5 * 60_000 })

  return (
    <div className="flex flex-col gap-1.5">
      <Link
        to="/projects/$projectId/work-orders/"
        params={{ projectId: wo.project_id }}
        search={{ page: 1 }}
        className="inline-flex w-fit items-center gap-1 text-2xs text-muted-foreground hover:text-foreground"
        data-testid="wo-back-link"
      >
        <ChevronLeft className="size-3" aria-hidden /> {messages.nav.workOrders}
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1
          className="m-0 font-mono text-2xl font-semibold tracking-tight text-accent tabular-nums"
          data-testid="wo-number"
        >
          {wo.number}
        </h1>
        <WoStatusBadge status={wo.status} />
        <WoTypePill type={wo.work_order_type} />
      </div>
      <div className="flex flex-wrap gap-x-3.5 gap-y-1 text-xs text-muted-foreground">
        {project.data && (
          <SublineItem label={messages.workOrders.subline.project} value={project.data.code} mono />
        )}
        {wo.posted_at && (
          <SublineItem
            label={messages.workOrders.subline.postedShort}
            value={formatDate(new Date(wo.posted_at))}
            mono
          />
        )}
      </div>
    </div>
  )
}

function SublineItem({
  label,
  value,
  mono,
}: {
  label: string
  value: string
  mono?: boolean
}) {
  return (
    <span>
      {label}:{' '}
      <strong
        className={
          mono
            ? 'font-mono font-medium tabular-nums text-foreground'
            : 'font-medium text-foreground'
        }
      >
        {value}
      </strong>
    </span>
  )
}
