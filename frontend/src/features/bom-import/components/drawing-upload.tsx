import { Button } from '@/components/ui/button'
import { FileText, Loader2, Upload } from 'lucide-react'
import { type ChangeEvent, useState } from 'react'
import { toast } from 'sonner'
import { useAttachDrawings } from '../api/use-attach-drawings'
import { DrawingAttachResult } from './drawing-attach-result'

/**
 * Add drawings to a project that already exists — a later revision, or a
 * package whose PDFs arrived after its data.
 *
 * The import screen does this in its own flow; this is the same act reached
 * from the project, for everything that comes afterwards.
 */
export function DrawingUpload({ projectId }: { projectId: number }) {
  const [files, setFiles] = useState<File[]>([])
  const { attach, reset, progress, result } = useAttachDrawings()

  function onPick(event: ChangeEvent<HTMLInputElement>) {
    setFiles(
      Array.from(event.target.files ?? []).filter((f) => f.name.toLowerCase().endsWith('.pdf')),
    )
    reset()
    event.target.value = ''
  }

  async function onAttach() {
    const attached = await attach(projectId, files)
    setFiles([])
    if (attached.failed.length) {
      toast.error(`Не вдалося завантажити: ${attached.failed.join(', ')}`)
    } else {
      toast.success(
        `Завантажено ${attached.sheets} аркушів, прив'язано ${attached.linkedParts} деталей`,
      )
    }
  }

  return (
    <section className="space-y-4 rounded-xl border p-5">
      <div>
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <FileText size={18} aria-hidden="true" />
          Додати креслення
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Кожна сторінка стане аркушем креслення, а деталі й марки самі знайдуть свою сторінку —
          імпорт запам’ятав, звідки прочитано кожен рядок.
        </p>
      </div>

      <label className="flex w-fit cursor-pointer items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
        <Upload size={14} aria-hidden="true" />
        Вибрати PDF-файли
        <input
          type="file"
          accept="application/pdf,.pdf"
          multiple
          className="sr-only"
          onChange={onPick}
        />
      </label>

      {files.length > 0 && (
        <ul className="space-y-1">
          {files.map((f) => (
            <li key={f.name} className="flex justify-between gap-4 font-mono text-xs">
              <span className="truncate">{f.name}</span>
              <span className="shrink-0 text-muted-foreground">
                {(f.size / 1048576).toFixed(1)} МБ
              </span>
            </li>
          ))}
        </ul>
      )}

      {progress && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 size={14} className="animate-spin" aria-hidden="true" />
          {progress.done < progress.total
            ? `Обробляю ${progress.done + 1} з ${progress.total}: ${progress.current}`
            : progress.current}
        </p>
      )}

      <Button onClick={onAttach} disabled={!files.length || progress !== null}>
        <Upload size={14} aria-hidden="true" />
        Завантажити креслення
      </Button>

      {result && <DrawingAttachResult result={result} />}
    </section>
  )
}
