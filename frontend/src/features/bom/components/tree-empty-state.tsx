import { EmptyState } from '@/components/ui/empty-state'
import { messages } from '@/lib/i18n/messages'
import { Layers } from 'lucide-react'

/**
 * Empty placeholder for the nomenclature tree. Reuses the project-wide
 * `EmptyState` (icon + dashed border + title) so the empty layout matches
 * the BOM tree, projects table, and other list surfaces (`bom-tree.tsx:138`
 * uses the same icon + i18n key).
 *
 * Rendered inside the `role="tree"` container — the tree role itself stays
 * mounted so screen readers still announce the landmark even when no rows
 * are present.
 */
export function TreeEmptyState() {
  return <EmptyState icon={Layers} title={messages.bom.empty} />
}
