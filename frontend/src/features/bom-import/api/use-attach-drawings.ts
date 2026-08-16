import { useState } from 'react'
import { useLinkDrawings, useUploadDrawings } from './import-mutations'

/**
 * Upload a package's PDFs and attach them to their parts, as one act.
 *
 * Attaching is not a decision the operator makes — every uploaded page belongs
 * to whichever row named it, and there is no version of this where someone
 * wants the files stored but not connected. So it runs on its own, and the
 * caller gets one progress line and one result.
 *
 * Files go up one request at a time because the server renders a preview per
 * page; a whole package in a single request would sit there looking hung.
 */

export type AttachProgress = { done: number; total: number; current: string }

export type AttachResult = {
  files: number
  sheets: number
  linkedParts: number
  linkedAssemblies: number
  unmatched: string[]
  failed: string[]
}

export function useAttachDrawings() {
  const upload = useUploadDrawings()
  const link = useLinkDrawings()
  const [progress, setProgress] = useState<AttachProgress | null>(null)
  const [result, setResult] = useState<AttachResult | null>(null)

  async function attach(projectId: number, files: File[]): Promise<AttachResult> {
    let sheets = 0
    let uploadedFiles = 0
    const failed: string[] = []

    for (const [index, file] of files.entries()) {
      setProgress({ done: index, total: files.length, current: file.name })
      try {
        const uploadResult = await upload.mutateAsync({ projectId, files: [file] })
        uploadedFiles += uploadResult.uploaded_files
        sheets += uploadResult.created_sheets
        failed.push(...uploadResult.failed)
      } catch {
        failed.push(file.name)
      }
    }

    setProgress({ done: files.length, total: files.length, current: 'прив’язую до деталей' })
    const linked = await link.mutateAsync(projectId)
    setProgress(null)

    const attached: AttachResult = {
      files: uploadedFiles,
      sheets,
      linkedParts: linked.linked_parts,
      linkedAssemblies: linked.linked_assemblies,
      unmatched: linked.unmatched,
      failed,
    }
    setResult(attached)
    return attached
  }

  function reset() {
    setProgress(null)
    setResult(null)
  }

  return { attach, reset, progress, result, isRunning: progress !== null }
}
