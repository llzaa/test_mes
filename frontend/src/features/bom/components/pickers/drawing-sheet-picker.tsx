import { useQueries, useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'

import {
  drawingFilesQuery,
  drawingSheetByIdQuery,
  drawingSheetsQuery,
} from '../../queries/pickers-queries'
import { PickerShell } from './picker-shell'

interface DrawingSheetPickerProps {
  value: number | null
  onChange: (id: number | null) => void
  /** Project scope (drawing files belong to a project). */
  projectId: number
  disabled?: boolean
  placeholder?: string
  id?: string
  name?: string
}

interface FlatSheetItem {
  id: number
  fileName: string
  sheetNo: string
  pdfPageNumber: number
}

/**
 * DrawingSheet FK picker. Two-stage under the hood:
 *  1. Load all drawing files for the project.
 *  2. For each file, lazy-load its sheets in parallel via `useQueries`.
 *
 * Items are then flattened into `${fileName} / Лист ${sheetNo}` for a flat
 * combobox UX in Phase 2. The N+1-ish pattern is tolerable here because:
 *  - Drawing-file count per project is typically small (single digits).
 *  - Each `drawingSheetsQuery(fileId)` has its own cache key, so re-renders
 *    elsewhere don't re-fetch.
 *  - A nested file→sheet UX can land later without changing this component
 *    surface.
 *
 * Filtering (file name + sheet number) is performed client-side over the
 * already-flattened list — backend `q` is only honored at file level.
 */
export function DrawingSheetPicker({
  value,
  onChange,
  projectId,
  disabled,
  placeholder,
  id,
  name,
}: DrawingSheetPickerProps) {
  const [search, setSearch] = useState('')
  const { data: files } = useQuery(drawingFilesQuery(projectId))

  const fileList = files ?? []
  const sheetQueries = useQueries({
    queries: fileList.map((f) => drawingSheetsQuery(f.id)),
  })

  // Eagerly fetch the currently-selected sheet by id so the trigger label
  // always renders correctly — the listing endpoints are paginated (100
  // files per project, 200 sheets per file), so a sheet attached to a
  // file outside the first page would otherwise appear as the empty
  // placeholder even though `value` is set.
  const { data: preselected } = useQuery(drawingSheetByIdQuery(value))

  const items = useMemo<readonly FlatSheetItem[]>(() => {
    const seen = new Set<number>()
    const out: FlatSheetItem[] = []
    if (preselected) {
      out.push({
        id: preselected.id,
        fileName: preselected.file_name,
        sheetNo: preselected.sheet_no,
        pdfPageNumber: preselected.pdf_page_number,
      })
      seen.add(preselected.id)
    }
    for (let i = 0; i < fileList.length; i += 1) {
      const f = fileList[i]
      if (!f) continue
      const sheets = sheetQueries[i]?.data ?? []
      for (const s of sheets) {
        if (seen.has(s.id)) continue
        out.push({
          id: s.id,
          fileName: f.name,
          sheetNo: s.sheet_no,
          pdfPageNumber: s.pdf_page_number,
        })
        seen.add(s.id)
      }
    }
    return out
    // sheetQueries identity changes every render but its `data` slots don't —
    // hash via stringified ids of files + a cumulative count to avoid
    // recomputing on noise. For Phase 2 simplicity we trust React Query
    // caching to keep things stable; the array shape is small.
  }, [fileList, sheetQueries, preselected])

  const filtered = useMemo<readonly FlatSheetItem[]>(() => {
    if (!search) return items
    const s = search.toLowerCase()
    return items.filter((it) => {
      if (it.fileName.toLowerCase().includes(s)) return true
      if (it.sheetNo.toLowerCase().includes(s)) return true
      return false
    })
  }, [items, search])

  const isLoading = sheetQueries.some((q) => q.isLoading)

  return (
    <PickerShell
      value={value}
      onChange={onChange}
      items={filtered}
      toId={(it) => it.id}
      toLabel={(it) => `${it.fileName} / Лист ${it.sheetNo}`}
      toSubLabel={(it) => `PDF ст. ${it.pdfPageNumber}`}
      search={search}
      onSearchChange={setSearch}
      isLoading={isLoading}
      placeholder={placeholder ?? 'Виберіть креслення…'}
      emptyMessage="Не знайдено"
      disabled={disabled}
      id={id}
      name={name}
    />
  )
}
