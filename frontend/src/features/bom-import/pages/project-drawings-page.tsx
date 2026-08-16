import { drawingFilesQuery } from '@/features/bom/queries/pickers-queries'
import { useSuspenseQuery } from '@tanstack/react-query'
import { FileText } from 'lucide-react'
import { DrawingUpload } from '../components/drawing-upload'

/**
 * Drawings of one project: what is already attached, and a way to add more.
 *
 * Lives under the project rather than on the import screen because drawings
 * arrive on their own schedule — a package is often imported from data first
 * and the PDFs turn up later, or a single revised sheet needs adding months
 * on. Tying the upload to the import session would have made both impossible.
 */
export function ProjectDrawingsPage({ projectId }: { projectId: number }) {
  const { data: files } = useSuspenseQuery(drawingFilesQuery(projectId))
  const totalSheets = files.reduce((sum, f) => sum + f.sheet_count, 0)

  return (
    <div className="mx-auto max-w-[1280px]">
      <header className="mb-6">
        <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">Креслення</h1>
        <div className="mt-1 text-sm text-muted-foreground">
          {files.length} файлів · {totalSheets} аркушів
        </div>
      </header>

      {files.length > 0 && (
        <section className="mb-6 overflow-x-auto rounded-xl border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left text-xs text-muted-foreground">
                <th className="px-4 py-2.5 font-medium">Файл</th>
                <th className="px-4 py-2.5 font-medium">Аркушів</th>
              </tr>
            </thead>
            <tbody>
              {files.map((file) => (
                <tr key={file.id} className="border-b last:border-0">
                  <td className="px-4 py-2.5">
                    <span className="inline-flex items-center gap-2">
                      <FileText size={14} aria-hidden="true" className="text-muted-foreground" />
                      {file.name}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono tabular-nums">{file.sheet_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <DrawingUpload projectId={projectId} />
    </div>
  )
}
