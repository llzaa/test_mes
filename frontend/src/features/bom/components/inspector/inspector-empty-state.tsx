import { EmptyState } from '@/components/ui/empty-state'
import { messages } from '@/lib/i18n/messages'
import { MousePointerClick } from 'lucide-react'

/**
 * Body for the persistent inspector panel when nothing is selected. Wraps the
 * shared `EmptyState` primitive but drops the dashed-card chrome so the empty
 * state blends into the panel rather than reading as a separate object.
 */
export function InspectorEmptyState() {
  return (
    <div className="flex h-full items-center justify-center p-6">
      <EmptyState
        icon={MousePointerClick}
        title={messages.bom.inspector.emptyState.title}
        body={messages.bom.inspector.emptyState.body}
        className="border-none bg-transparent"
      />
    </div>
  )
}
