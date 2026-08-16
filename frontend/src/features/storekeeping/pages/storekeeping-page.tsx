import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { IssuedTodayTable } from '../components/issued-today-table'
import { PendingQueueTable } from '../components/pending-queue-table'
import { storekeepingPendingQuery, storekeepingTodayQuery } from '../queries/storekeeping-queries'

/**
 * Admin-only storekeeper workbench (`/storekeeping/`).
 *
 *  - top section: ISSUED work orders with active reservations (queue).
 *  - bottom section: material-issue notes posted today.
 *
 * Initial data comes from the route loader (see
 * `routes/storekeeping/index.tsx`), so both `useSuspenseQuery` calls are
 * cache-hits on first render — no spinner flash.
 */
export function StorekeepingPage() {
  const { data: pending } = useSuspenseQuery(storekeepingPendingQuery())
  const { data: today } = useSuspenseQuery(storekeepingTodayQuery())

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-medium">{messages.storekeeping.title}</h1>

      <section className="space-y-3">
        <h2 className="text-lg font-medium">{messages.storekeeping.pending.title}</h2>
        <PendingQueueTable rows={pending} />
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-medium">{messages.storekeeping.today.title}</h2>
        <IssuedTodayTable rows={today} />
      </section>
    </div>
  )
}
