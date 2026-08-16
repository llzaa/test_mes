import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { drawingSheetsQuery } from '@/features/bom/queries/pickers-queries'
import type { DrawingSheetOut } from '@/lib/api/generated/types.ts/drawingSheetOut'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Loader2,
  Maximize2,
  Minus,
  Plus,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { PdfCanvas } from './pdf-canvas'
import { usePdfDocument } from './use-pdf-document'

const M = messages.bom.inspector.drawing.viewer

const ZOOM_MIN = 0.25
const ZOOM_MAX = 8
const ZOOM_STEP = 0.25

interface DrawingFullscreenViewerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  initialSheet: DrawingSheetOut
}

/**
 * Fullscreen PDF viewer modal — vector-rendered via pdf.js so zoom stays
 * crisp at any scale. Navigates between sheets within the same file via
 * the same listing endpoint the picker already caches.
 *
 * Lazy-imported by `DrawingPreviewCard` so pdf.js (~600 kB) doesn't land
 * in the initial bundle. State (current sheet + zoom) lives here, not in
 * the URL — viewer is ephemeral; re-opening starts fresh.
 */
export function DrawingFullscreenViewer({
  open,
  onOpenChange,
  initialSheet,
}: DrawingFullscreenViewerProps) {
  const [activeSheet, setActiveSheet] = useState<DrawingSheetOut>(initialSheet)
  const [scale, setScale] = useState(1)
  // Auto-fit flag: when set, the viewer recomputes `scale` from the
  // current page's intrinsic size and the body's client size whenever the
  // doc loads, the active sheet changes, or the window resizes. Manual
  // zoom (+/-/wheel) disables auto-fit so the user keeps control.
  const [autoFit, setAutoFit] = useState(true)
  const bodyRef = useRef<HTMLDivElement | null>(null)

  // When the consumer opens the modal again with a different starting sheet,
  // resync — common case: user clicks card for B2-3, closes, clicks B2-4.
  useEffect(() => {
    if (open) {
      setActiveSheet(initialSheet)
      setAutoFit(true)
    }
  }, [open, initialSheet])

  const { data: siblings } = useQuery({
    ...drawingSheetsQuery(activeSheet.file_id),
    enabled: open,
  })

  const orderedSiblings = useMemo<DrawingSheetOut[]>(
    () => (siblings ?? []).slice().sort((a, b) => a.pdf_page_number - b.pdf_page_number),
    [siblings],
  )
  const currentIndex = orderedSiblings.findIndex((s) => s.id === activeSheet.id)
  const prevSheet = currentIndex > 0 ? orderedSiblings[currentIndex - 1] : null
  const nextSheet =
    currentIndex >= 0 && currentIndex < orderedSiblings.length - 1
      ? orderedSiblings[currentIndex + 1]
      : null

  const { doc, loading, error } = usePdfDocument(open ? activeSheet.pdf_url : null)

  const computeFitScale = useCallback(async (): Promise<number | null> => {
    const node = bodyRef.current
    if (!doc || !node) return null
    const page = await doc.getPage(activeSheet.pdf_page_number)
    const v = page.getViewport({ scale: 1 })
    // Subtract padding (p-4 = 16px each side) to avoid the canvas touching
    // the body edges; clamp into the allowed zoom band.
    const availW = Math.max(1, node.clientWidth - 32)
    const availH = Math.max(1, node.clientHeight - 32)
    const fitScale = Math.min(availW / v.width, availH / v.height)
    return Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, +fitScale.toFixed(2)))
  }, [doc, activeSheet.pdf_page_number])

  // Re-fit when the doc/page loads or the window resizes (only while autoFit is on).
  useEffect(() => {
    if (!open || !autoFit || !doc) return
    let cancelled = false
    const apply = () => {
      computeFitScale().then((s) => {
        if (!cancelled && s != null) setScale(s)
      })
    }
    apply()
    const onResize = () => apply()
    window.addEventListener('resize', onResize)
    return () => {
      cancelled = true
      window.removeEventListener('resize', onResize)
    }
  }, [open, autoFit, doc, computeFitScale])

  const zoomIn = useCallback(() => {
    setAutoFit(false)
    setScale((s) => Math.min(ZOOM_MAX, +(s + ZOOM_STEP).toFixed(2)))
  }, [])
  const zoomOut = useCallback(() => {
    setAutoFit(false)
    setScale((s) => Math.max(ZOOM_MIN, +(s - ZOOM_STEP).toFixed(2)))
  }, [])
  const fit = useCallback(() => {
    setAutoFit(true)
  }, [])
  const actualSize = useCallback(() => {
    setAutoFit(false)
    setScale(1)
  }, [])

  // Keyboard: ←/→ for sheet navigation, +/- for zoom
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
      if (e.key === 'ArrowLeft' && prevSheet) {
        e.preventDefault()
        setActiveSheet(prevSheet)
      } else if (e.key === 'ArrowRight' && nextSheet) {
        e.preventDefault()
        setActiveSheet(nextSheet)
      } else if (e.key === '+' || e.key === '=') {
        e.preventDefault()
        zoomIn()
      } else if (e.key === '-') {
        e.preventDefault()
        zoomOut()
      } else if (e.key === '0') {
        e.preventDefault()
        fit()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, prevSheet, nextSheet, zoomIn, zoomOut, fit])

  // Wheel zoom (Ctrl + wheel — same convention as Figma / browser PDF viewers)
  useEffect(() => {
    const node = bodyRef.current
    if (!node || !open) return
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      setAutoFit(false)
      const delta = e.deltaY < 0 ? ZOOM_STEP : -ZOOM_STEP
      setScale((s) => Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, +(s + delta).toFixed(2))))
    }
    node.addEventListener('wheel', onWheel, { passive: false })
    return () => node.removeEventListener('wheel', onWheel)
  }, [open])

  const headerTitle = M.title
    .replace('{file}', activeSheet.file_name)
    .replace('{sheet}', activeSheet.sheet_no)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={false}
        className="grid h-screen max-h-screen w-screen max-w-none grid-rows-[auto_1fr] gap-0 overflow-hidden rounded-none border-0 p-0 shadow-none sm:max-w-none"
        aria-describedby={undefined}
      >
        <header
          data-slot="drawing-viewer-header"
          className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-secondary px-4 py-2.5"
        >
          <div className="min-w-0 flex-1">
            <DialogTitle className="truncate text-sm font-semibold">{headerTitle}</DialogTitle>
            <DialogDescription className="font-mono text-2xs tabular-nums">
              {M.page.replace('{page}', String(activeSheet.pdf_page_number))}
            </DialogDescription>
          </div>

          <div className="flex items-center gap-1">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => prevSheet && setActiveSheet(prevSheet)}
              disabled={!prevSheet}
              aria-label={M.prevSheet}
              className="size-8 p-0"
            >
              <ChevronLeft size={16} aria-hidden />
            </Button>
            <span className="min-w-[6ch] text-center font-mono text-xs tabular-nums text-muted-foreground">
              {currentIndex >= 0 ? currentIndex + 1 : '—'}/{orderedSiblings.length || '—'}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => nextSheet && setActiveSheet(nextSheet)}
              disabled={!nextSheet}
              aria-label={M.nextSheet}
              className="size-8 p-0"
            >
              <ChevronRight size={16} aria-hidden />
            </Button>
          </div>

          <div className="flex items-center gap-1">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={zoomOut}
              aria-label={M.zoomOut}
              className="size-8 p-0"
              disabled={scale <= ZOOM_MIN}
            >
              <Minus size={16} aria-hidden />
            </Button>
            <span className="min-w-[5ch] text-center font-mono text-xs tabular-nums text-muted-foreground">
              {Math.round(scale * 100)}%
            </span>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={zoomIn}
              aria-label={M.zoomIn}
              className="size-8 p-0"
              disabled={scale >= ZOOM_MAX}
            >
              <Plus size={16} aria-hidden />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={fit}
              aria-label={M.fit}
              className="size-8 p-0"
            >
              <Maximize2 size={14} aria-hidden />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={actualSize}
              className="h-8 px-2 font-mono text-2xs"
            >
              {M.actualSize}
            </Button>
            <a
              href={activeSheet.pdf_url}
              download={activeSheet.file_name}
              target="_blank"
              rel="noreferrer"
              aria-label={M.download}
              className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            >
              <Download size={16} aria-hidden />
            </a>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
              aria-label={M.close}
              className="size-8 p-0"
            >
              <X size={16} aria-hidden />
            </Button>
          </div>
        </header>

        <div
          ref={bodyRef}
          data-slot="drawing-viewer-body"
          // `safe center` (CSS Box Alignment L3) centers the canvas when it
          // fits the body, but falls back to start-alignment when the canvas
          // overflows — so zoomed-in users can scroll left/up past the
          // original center. Plain `justify-center` clips the leading edge
          // because flex pulls the item into negative scroll territory.
          className="flex overflow-auto bg-bg-primary p-4 [align-items:safe_center] [justify-content:safe_center]"
        >
          {loading && (
            <div className="m-auto flex flex-col items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-6 animate-spin" aria-hidden />
              <span>{M.loading}</span>
            </div>
          )}
          {error && !loading && (
            <div
              role="alert"
              className="m-auto flex max-w-sm flex-col items-center gap-3 rounded-md border border-status-cancelled/30 bg-status-cancelled/10 p-4 text-center text-sm text-status-cancelled-fg"
            >
              <span>{M.error}</span>
              <a
                href={activeSheet.pdf_url}
                download={activeSheet.file_name}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-md bg-secondary px-3 py-1.5 text-xs text-foreground hover:bg-accent"
              >
                <Download size={14} aria-hidden />
                {M.download}
              </a>
            </div>
          )}
          {doc && !loading && !error && (
            <PdfCanvas
              doc={doc}
              pageNumber={activeSheet.pdf_page_number}
              scale={scale}
              ariaLabel={`${activeSheet.file_name} · ${activeSheet.sheet_no}`}
              className={cn('rounded-sm bg-white shadow-lg', scale > 1 ? 'cursor-grab' : '')}
            />
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
