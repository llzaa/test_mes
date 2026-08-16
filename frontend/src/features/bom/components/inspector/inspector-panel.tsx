import type { SelectedNodeRef } from '../../types'
import { InspectorContent } from './inspector-content'
import { InspectorEmptyState } from './inspector-empty-state'
import { InspectorPanelHeader } from './inspector-panel-header'

interface InspectorPanelProps {
  projectId: number
  selected: SelectedNodeRef | null
  onClose: () => void
}

/**
 * Persistent right-column read-only inspector. Lives alongside the tree
 * (driven by the page's `ResizablePanelGroup`). Clicking different rows
 * swaps the body content without closing/reopening anything.
 *
 * Two render branches:
 *  1. `selected = null` → empty state (tree-pane stays usable).
 *  2. `selected` set → fetch + view (read-only).
 *
 * The header is always present so the column has a stable visual anchor.
 */
export function InspectorPanel({ projectId, selected, onClose }: InspectorPanelProps) {
  return (
    <aside
      data-slot="inspector-panel"
      className="flex h-full flex-col overflow-hidden rounded-md border border-border bg-card"
    >
      <InspectorPanelHeader selected={selected} onClose={onClose} />
      <div className="flex-1 overflow-y-auto">
        {selected === null ? (
          <InspectorEmptyState />
        ) : (
          <div className="p-3">
            <InspectorContent projectId={projectId} selected={selected} />
          </div>
        )}
      </div>
    </aside>
  )
}
