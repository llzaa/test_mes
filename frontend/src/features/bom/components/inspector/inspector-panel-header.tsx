import { Button } from '@/components/ui/button'
import { messages } from '@/lib/i18n/messages'
import { X } from 'lucide-react'
import type { SelectedNodeRef } from '../../types'
import { kindTitle } from './inspector-content'

interface InspectorPanelHeaderProps {
  selected: SelectedNodeRef | null
  onClose: () => void
}

/**
 * Sticky header for the read-only inspector panel. Always rendered (even
 * when nothing is selected, to anchor the right column visually); when no
 * selection it shows the empty-state title and no actions. Close (×) appears
 * whenever something is selected — the parent maps it to clearing the URL
 * `?node=` param.
 */
export function InspectorPanelHeader({ selected, onClose }: InspectorPanelHeaderProps) {
  const title = kindTitle(selected) || messages.bom.inspector.emptyState.title
  return (
    <div
      data-slot="inspector-panel-header"
      className="sticky top-0 z-10 flex items-start justify-between gap-2 rounded-t-md border-b border-border bg-card px-3 py-2"
    >
      <div className="min-w-0 space-y-0.5">
        <h2 className="truncate text-sm font-semibold tracking-tight text-foreground">{title}</h2>
        {selected !== null && (
          <p className="text-xs text-muted-foreground">{messages.bom.inspector.subtitles.view}</p>
        )}
      </div>
      {selected !== null && (
        <div className="flex shrink-0 items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={onClose}
            aria-label={messages.bom.inspector.closePanel}
          >
            <X size={16} aria-hidden />
          </Button>
        </div>
      )}
    </div>
  )
}
