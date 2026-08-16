import { Button } from '@/components/ui/button'
import { Plus } from 'lucide-react'
import type { ComponentType, SVGProps } from 'react'

interface DocLinesEmptyProps {
  /** Lucide icon (e.g. `Layers`). */
  icon: ComponentType<SVGProps<SVGSVGElement>>
  title: string
  body: string
  ctaLabel: string
  onAdd?: () => void
  /** Hide the CTA button (e.g. doc is posted / readonly). */
  disabled?: boolean
}

/**
 * Empty-state for line tables in document editors. Mirrors the mockup
 * `docTable.empty` block in `MES Design System/ui_kits/mes-app/screens/documents/*`:
 * large neutral icon + title + body + primary CTA.
 */
export function DocLinesEmpty({
  icon: Icon,
  title,
  body,
  ctaLabel,
  onAdd,
  disabled,
}: DocLinesEmptyProps) {
  return (
    <div className="flex flex-col items-center gap-2 py-10 text-center">
      <Icon className="size-7 text-text-muted" aria-hidden />
      <div className="text-sm font-medium text-text-primary">{title}</div>
      <div className="text-[11.5px] text-text-muted">{body}</div>
      {!disabled && onAdd && (
        <Button size="sm" onClick={onAdd} className="mt-3">
          <Plus aria-hidden className="mr-1 size-3" />
          {ctaLabel}
        </Button>
      )}
    </div>
  )
}
