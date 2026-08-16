import { Button } from '@/components/ui/button'
import { Link } from '@tanstack/react-router'
import type { LinkProps } from '@tanstack/react-router'
import { ChevronLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import { DocHeaderTitle, type SublineItem } from './doc-header-title'
import { DocStatusRail, type DocStatusRailProps } from './doc-status-rail'

interface DocEditorShellProps {
  docId: string
  /** Status from doc-status-rail — drives header badge + rail buttons. */
  status: DocStatusRailProps['status']
  /** Optional uppercase code badge before the doc-id (e.g. "MIN · ВИДАЧА В ЦЕХ"). */
  codeBadge?: string
  /** Back-link label (e.g. "Видачі в цех"). */
  backLabel: string
  /** TanStack Router target for the back link. */
  // biome-ignore lint/suspicious/noExplicitAny: TanStack Router LinkProps are too narrow to express generically here.
  backTo: LinkProps<any, any, any, any>
  subline?: SublineItem[]
  statusRail: Omit<DocStatusRailProps, 'docNumber' | 'status'>
  /** Form column content (left side of the 2-col grid). */
  children: ReactNode
}

/**
 * 2-col editor layout shared by all 4 document types (MIN / GR / PR / SR).
 *
 * Left column: back link + header title + form body (children).
 * Right column: sticky status rail with state-transition buttons + history + tools.
 *
 * Mirrors mockup `DocEditorShell` + `EDITOR_GRID`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:454,611`).
 */
export function DocEditorShell({
  docId,
  status,
  codeBadge,
  backLabel,
  backTo,
  subline,
  statusRail,
  children,
}: DocEditorShellProps) {
  return (
    <div
      className="mx-auto grid max-w-[1400px] items-start gap-5 p-6"
      style={{ gridTemplateColumns: 'minmax(0, 1fr) 280px' }}
      data-slot="doc-editor-shell"
    >
      <div className="flex min-w-0 flex-col gap-3">
        <Button
          asChild
          variant="ghost"
          size="xs"
          className="self-start text-[11px] font-normal text-text-secondary hover:bg-transparent hover:text-text-primary"
          data-slot="doc-back-link"
        >
          <Link {...backTo}>
            <ChevronLeft aria-hidden className="size-3" /> {backLabel}
          </Link>
        </Button>
        <DocHeaderTitle id={docId} status={status} codeBadge={codeBadge} subline={subline} />
        {children}
      </div>
      <DocStatusRail status={status} docNumber={docId} {...statusRail} />
    </div>
  )
}
