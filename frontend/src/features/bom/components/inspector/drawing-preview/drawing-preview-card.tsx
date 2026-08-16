import { Skeleton } from '@/components/ui/skeleton'
import { drawingSheetByIdQuery } from '@/features/bom/queries/pickers-queries'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import { FileText, Maximize2 } from 'lucide-react'
import { Suspense, lazy, useState } from 'react'

const M = messages.bom.inspector.drawing

const DrawingFullscreenViewer = lazy(() =>
  import('./drawing-fullscreen-viewer').then((m) => ({
    default: m.DrawingFullscreenViewer,
  })),
)

interface DrawingPreviewCardProps {
  sheetId: number | null | undefined
}

/**
 * Inspector-panel card showing the PDF page thumbnail (server-rendered PNG)
 * for a drawing sheet. Click → opens `DrawingFullscreenViewer` (lazy-loaded
 * to keep pdf.js out of the main bundle).
 *
 * Empty state when `sheetId` is null — keeps the card slot stable so the
 * inspector layout doesn't jump when an entity gets a sheet attached.
 */
export function DrawingPreviewCard({ sheetId }: DrawingPreviewCardProps) {
  const [open, setOpen] = useState(false)
  const [imgFailed, setImgFailed] = useState(false)
  const { data: sheet, isLoading } = useQuery(drawingSheetByIdQuery(sheetId))

  if (!sheetId) {
    return (
      <div
        data-slot="drawing-preview-empty"
        className="flex min-h-[120px] items-center justify-center rounded-md border border-dashed border-border-light bg-card text-xs text-muted-foreground"
      >
        {M.empty}
      </div>
    )
  }

  if (isLoading || !sheet) {
    return (
      <div data-slot="drawing-preview-loading" className="space-y-2">
        <Skeleton className="h-[200px] w-full rounded-md" />
        <Skeleton className="h-3 w-2/3" />
      </div>
    )
  }

  const ariaLabel = `${M.openFullscreen}: ${sheet.file_name}, ${sheet.sheet_no}`

  return (
    <>
      <button
        type="button"
        data-slot="drawing-preview-card"
        onClick={() => setOpen(true)}
        aria-label={ariaLabel}
        className={cn(
          'group relative flex w-full flex-col gap-0 overflow-hidden rounded-md border border-border bg-card text-left transition-all',
          'hover:border-accent hover:shadow-[var(--shadow-glow-accent)]',
          'focus-visible:border-accent focus-visible:shadow-[var(--shadow-glow-accent)] focus-visible:outline-none',
        )}
      >
        <div className="relative flex h-[200px] items-center justify-center overflow-hidden bg-white">
          {imgFailed ? (
            <div className="flex flex-col items-center gap-1.5 text-muted-foreground">
              <FileText size={36} strokeWidth={1.25} aria-hidden />
              <span className="text-2xs uppercase tracking-wider">{M.loadFailed}</span>
            </div>
          ) : (
            <img
              src={sheet.preview_url}
              alt={M.previewAlt.replace('{sheet}', sheet.sheet_no)}
              loading="lazy"
              className="max-h-full max-w-full object-contain"
              onError={() => setImgFailed(true)}
            />
          )}
          <div
            data-slot="drawing-preview-hover-overlay"
            className="pointer-events-none absolute inset-0 grid place-items-center bg-black/0 opacity-0 transition-all group-hover:bg-black/30 group-hover:opacity-100 group-focus-visible:bg-black/30 group-focus-visible:opacity-100"
          >
            <span className="inline-flex items-center gap-1.5 rounded-md bg-bg-primary/90 px-3 py-1.5 text-xs font-medium text-foreground shadow-md">
              <Maximize2 size={14} aria-hidden />
              {M.openFullscreen}
            </span>
          </div>
        </div>
        <div className="space-y-0.5 border-t border-border bg-bg-secondary/40 px-3 py-2">
          <div className="truncate text-xs text-muted-foreground">{sheet.file_name}</div>
          <div className="font-mono text-xs tabular-nums text-foreground">
            {sheet.sheet_no}
            <span className="px-1.5 text-muted-foreground">·</span>
            {sheet.page_count
              ? M.pageOf
                  .replace('{page}', String(sheet.pdf_page_number))
                  .replace('{total}', String(sheet.page_count))
              : M.viewer.page.replace('{page}', String(sheet.pdf_page_number))}
          </div>
        </div>
      </button>

      <a
        href={sheet.pdf_url}
        target="_blank"
        rel="noopener noreferrer"
        // Stop the click bubbling to the parent <button> so the inline PDF
        // link doesn't ALSO open the fullscreen viewer.
        onClick={(e) => e.stopPropagation()}
        className="mt-1 inline-flex items-center gap-1 text-2xs text-muted-foreground hover:text-foreground"
      >
        <FileText size={12} aria-hidden />
        {M.openPdf}
      </a>

      {open && (
        <Suspense fallback={null}>
          <DrawingFullscreenViewer open={open} onOpenChange={setOpen} initialSheet={sheet} />
        </Suspense>
      )}
    </>
  )
}
