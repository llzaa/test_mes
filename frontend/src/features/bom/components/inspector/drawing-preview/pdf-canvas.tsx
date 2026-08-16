import type { PDFDocumentProxy } from 'pdfjs-dist'
import { useEffect, useRef, useState } from 'react'

interface PdfCanvasProps {
  doc: PDFDocumentProxy
  pageNumber: number
  scale: number
  ariaLabel?: string
  className?: string
}

/**
 * Renders a single PDF page onto a canvas at the given scale. Re-renders
 * when `pageNumber` or `scale` changes; the previous render is cancelled so
 * fast scroll-zoom doesn't pile up render tasks.
 *
 * Pixel ratio: scaled by devicePixelRatio so HiDPI displays get crisp
 * output. CSS sizing uses the unscaled viewport — the canvas backing store
 * is bigger but visually identical, which is the standard pdf.js HiDPI
 * recipe.
 */
export function PdfCanvas({ doc, pageNumber, scale, ariaLabel, className }: PdfCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [renderError, setRenderError] = useState<string | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    let cancelled = false
    let renderTask: { cancel: () => void } | null = null
    ;(async () => {
      try {
        const page = await doc.getPage(pageNumber)
        if (cancelled) return
        const dpr = Math.max(1, window.devicePixelRatio || 1)
        const viewport = page.getViewport({ scale: scale * dpr })
        const cssViewport = page.getViewport({ scale })

        canvas.width = Math.floor(viewport.width)
        canvas.height = Math.floor(viewport.height)
        canvas.style.width = `${Math.floor(cssViewport.width)}px`
        canvas.style.height = `${Math.floor(cssViewport.height)}px`

        const ctx = canvas.getContext('2d')
        if (!ctx) {
          setRenderError('Canvas context unavailable')
          return
        }
        const task = page.render({ canvasContext: ctx, viewport, canvas })
        renderTask = task
        await task.promise
        if (!cancelled) setRenderError(null)
      } catch (err: unknown) {
        if (cancelled) return
        // pdf.js throws { name: 'RenderingCancelledException' } when we cancel;
        // that's expected during fast zoom and not an error worth surfacing.
        const name = (err as { name?: string }).name
        if (name === 'RenderingCancelledException') return
        setRenderError(err instanceof Error ? err.message : String(err))
      }
    })()

    return () => {
      cancelled = true
      renderTask?.cancel()
    }
  }, [doc, pageNumber, scale])

  return (
    <>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={ariaLabel}
        className={className}
        data-slot="pdf-canvas"
      />
      {renderError && (
        <div
          role="alert"
          className="absolute inset-0 grid place-items-center text-xs text-status-cancelled"
        >
          {renderError}
        </div>
      )}
    </>
  )
}
