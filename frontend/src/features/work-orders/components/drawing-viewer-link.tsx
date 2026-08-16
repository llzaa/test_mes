import { drawingSheetByIdQuery } from '@/features/bom/queries/pickers-queries'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { Suspense, lazy, useState } from 'react'

const DrawingFullscreenViewer = lazy(() =>
  import('@/features/bom/components/inspector/drawing-preview/drawing-fullscreen-viewer').then(
    (m) => ({ default: m.DrawingFullscreenViewer }),
  ),
)

interface DrawingViewerLinkProps {
  sheetId: number | null | undefined
  label: string
}

/**
 * Inline link that opens the same fullscreen PDF viewer used in the BOM
 * inspector (`DrawingFullscreenViewer`). Lazy-loads pdf.js on first click.
 * Renders a fallback `—` if `sheetId` is null.
 */
export function DrawingViewerLink({ sheetId, label }: DrawingViewerLinkProps) {
  const [open, setOpen] = useState(false)
  const { data: sheet } = useQuery(drawingSheetByIdQuery(sheetId))

  if (!sheetId) {
    return <span className="text-muted-foreground">—</span>
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1.5 font-mono text-sm text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:underline"
      >
        <span>{label}</span>
        <ExternalLink className="size-3.5" aria-hidden />
      </button>
      {open && sheet && (
        <Suspense fallback={null}>
          <DrawingFullscreenViewer open={open} onOpenChange={setOpen} initialSheet={sheet} />
        </Suspense>
      )}
    </>
  )
}
