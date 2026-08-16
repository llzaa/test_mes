import { messages } from '@/lib/i18n/messages'
import { CheckCircle2, RotateCw } from 'lucide-react'

interface Props {
  dirty: boolean
  changedCount: number
}

export function CutPlanSyncBadge({ dirty, changedCount }: Props) {
  if (!dirty) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-success/40 bg-success/10 px-2 py-0.5 text-[10.5px] font-semibold text-success">
        <CheckCircle2 className="size-2.5" /> {messages.cutPlan.editor.sync.clean}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-warning/40 bg-warning/10 px-2 py-0.5 text-[10.5px] font-semibold text-warning">
      <RotateCw className="size-2.5" /> {messages.cutPlan.editor.sync.dirty} · {changedCount}
    </span>
  )
}
