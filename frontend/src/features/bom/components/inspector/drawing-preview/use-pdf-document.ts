import { useEffect, useState } from 'react'

import type { PDFDocumentProxy } from 'pdfjs-dist'

let pdfjsModulePromise: Promise<typeof import('pdfjs-dist')> | null = null

async function ensurePdfjs(): Promise<typeof import('pdfjs-dist')> {
  if (pdfjsModulePromise) return pdfjsModulePromise
  pdfjsModulePromise = (async () => {
    const lib = await import('pdfjs-dist')
    if (!lib.GlobalWorkerOptions.workerSrc) {
      const workerUrl = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
      lib.GlobalWorkerOptions.workerSrc = workerUrl
    }
    return lib
  })()
  return pdfjsModulePromise
}

interface UsePdfDocumentResult {
  doc: PDFDocumentProxy | null
  loading: boolean
  error: Error | null
}

/**
 * Loads a PDF document via pdf.js when `url` is set. Returns the document
 * proxy plus loading/error state. Cancels the load if the consumer unmounts
 * or the URL changes mid-flight to avoid stale results clobbering newer ones.
 *
 * pdf.js bundle (~600 kB) is dynamic-imported on first call — keeps the
 * inspector card itself out of the main chunk. Worker URL is resolved by
 * Vite via `?url` so the file gets a hashed asset path in production.
 */
export function usePdfDocument(url: string | null | undefined): UsePdfDocumentResult {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    if (!url) {
      setDoc(null)
      setLoading(false)
      setError(null)
      return
    }

    let cancelled = false
    let task: { destroy: () => Promise<void> } | null = null
    setLoading(true)
    setError(null)
    setDoc(null)

    ensurePdfjs()
      .then((lib) => {
        if (cancelled) return
        const loadingTask = lib.getDocument({ url })
        task = loadingTask
        return loadingTask.promise
      })
      .then((document) => {
        if (cancelled || !document) return
        setDoc(document)
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setError(err instanceof Error ? err : new Error(String(err)))
        setLoading(false)
      })

    return () => {
      cancelled = true
      task?.destroy().catch(() => {
        /* destroy can reject if the task already settled — safe to swallow */
      })
    }
  }, [url])

  return { doc, loading, error }
}
