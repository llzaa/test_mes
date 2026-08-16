import { Shell } from '@/components/layout/shell'
import { Button } from '@/components/ui/button'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, FileJson, FileText, Loader2, Upload } from 'lucide-react'
import { type ChangeEvent, useState } from 'react'
import { toast } from 'sonner'
import {
  type CommitOut,
  type PreviewOut,
  useCommitImport,
  usePreviewImport,
} from '../api/import-mutations'
import { useAttachDrawings } from '../api/use-attach-drawings'
import { DrawingAttachResult } from '../components/drawing-attach-result'
import { ImportReport } from '../components/import-report'

/**
 * Import a project's BOM from a JSON payload.
 *
 * Deliberately two steps. The first parses and reconciles without writing, so
 * the operator sees the arithmetic verdict before anything reaches the
 * database; only then does the second step commit. A package too large to
 * extract in one go arrives as several payloads — the import is additive, so
 * they are pasted one after another and the project assembles itself.
 */

type Stage = 'input' | 'previewed' | 'committed'

function errorMessage(err: unknown): string {
  const parsed = err as { errors?: Record<string, string[]>; message?: string }
  if (parsed?.errors) {
    return Object.entries(parsed.errors)
      .map(([field, msgs]) =>
        field === 'non_field_errors' ? msgs.join('; ') : `${field}: ${msgs.join('; ')}`,
      )
      .join('\n')
  }
  return parsed?.message ?? 'Невідома помилка'
}

export function BomImportPage() {
  const isAdmin = useIsAdmin()
  const navigate = useNavigate()
  const [raw, setRaw] = useState('')
  const [parseError, setParseError] = useState<string | null>(null)
  const [preview, setPreview] = useState<PreviewOut | null>(null)
  const [committed, setCommitted] = useState<CommitOut | null>(null)
  const [stage, setStage] = useState<Stage>('input')
  // Survives clearing the form: once a chunk has created the project, every
  // later chunk must extend that project rather than try to create it again.
  const [targetProjectId, setTargetProjectId] = useState<number | null>(null)

  const [pdfs, setPdfs] = useState<File[]>([])

  const previewMutation = usePreviewImport()
  const commitMutation = useCommitImport()
  const drawings = useAttachDrawings()

  function onPickPdfs(event: ChangeEvent<HTMLInputElement>) {
    setPdfs(
      Array.from(event.target.files ?? []).filter((f) => f.name.toLowerCase().endsWith('.pdf')),
    )
    event.target.value = ''
  }

  function readPayload(): Record<string, unknown> | null {
    try {
      const parsed = JSON.parse(raw)
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
        setParseError('Очікується об’єкт JSON верхнього рівня')
        return null
      }
      setParseError(null)
      return parsed as Record<string, unknown>
    } catch (err) {
      setParseError(`Це не валідний JSON: ${(err as Error).message}`)
      return null
    }
  }

  function onFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    file.text().then((text) => {
      setRaw(text)
      setStage('input')
      setPreview(null)
      setCommitted(null)
      setParseError(null)
    })
    event.target.value = ''
  }

  function onPreview() {
    const payload = readPayload()
    if (!payload) return
    previewMutation.mutate(
      { payload, project_id: targetProjectId },
      {
        onSuccess: (data) => {
          setPreview(data)
          setStage('previewed')
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  function onCommit() {
    const payload = readPayload()
    if (!payload) return
    commitMutation.mutate(
      { payload, project_id: targetProjectId },
      {
        onSuccess: async (data) => {
          setCommitted(data)
          setTargetProjectId(data.project_id)
          setStage('committed')
          toast.success(
            data.created_project
              ? `Проєкт ${data.project_code} створено`
              : `Проєкт ${data.project_code} доповнено`,
          )
          // The drawings were picked alongside the JSON, so finish the job:
          // upload them and let every row find the page it named.
          if (pdfs.length > 0) {
            const attached = await drawings.attach(data.project_id, pdfs)
            setPdfs([])
            if (attached.failed.length) {
              toast.error(`Не вдалося завантажити: ${attached.failed.join(', ')}`)
            }
          }
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  /** Clear the form but keep importing into the same project. */
  function onNextChunk() {
    setRaw('')
    setPdfs([])
    drawings.reset()
    setPreview(null)
    setCommitted(null)
    setParseError(null)
    setStage('input')
  }

  /** Start over, unbound from any project. */
  function onReset() {
    onNextChunk()
    setTargetProjectId(null)
  }

  if (!isAdmin) {
    return (
      <Shell>
        <div className="mx-auto max-w-[1280px]">
          <p className="text-sm text-muted-foreground">
            Імпорт проєктів доступний лише адміністраторам.
          </p>
        </div>
      </Shell>
    )
  }

  return (
    <Shell>
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6">
          <Link
            to="/projects/"
            className="mb-2 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft size={14} aria-hidden="true" />
            Проєкти
          </Link>
          <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
            Імпорт проєкту з JSON
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Вставте JSON зі складом виробу. Система звірить кількості й маси, покаже, що буде
            створено, і запише лише після підтвердження.
          </p>
        </header>

        {stage !== 'committed' && (
          <section className="mb-6">
            <div className="mb-2 flex items-center justify-between gap-3">
              <label htmlFor="payload" className="text-sm font-medium">
                JSON зі складом виробу
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
                <FileJson size={14} aria-hidden="true" />
                Завантажити файл
                <input
                  type="file"
                  accept="application/json,.json"
                  className="sr-only"
                  onChange={onFile}
                />
              </label>
            </div>
            <textarea
              id="payload"
              value={raw}
              onChange={(e) => {
                setRaw(e.target.value)
                setStage('input')
                setPreview(null)
              }}
              spellCheck={false}
              placeholder='{ "schema_version": "1.0", "project": { … }, "materials": [ … ], "parts": [ … ], "assemblies": [ … ] }'
              className="h-64 w-full resize-y rounded-lg border bg-background p-3 font-mono text-xs leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            {parseError && (
              <p className="mt-2 text-sm text-destructive whitespace-pre-line">{parseError}</p>
            )}

            <div className="mt-4 rounded-lg border border-dashed p-3">
              <label className="flex w-fit cursor-pointer items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
                <FileText size={14} aria-hidden="true" />
                Креслення пакета (PDF) — необов’язково
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  multiple
                  className="sr-only"
                  onChange={onPickPdfs}
                />
              </label>
              {pdfs.length > 0 ? (
                <ul className="mt-2 space-y-1">
                  {pdfs.map((f) => (
                    <li key={f.name} className="flex justify-between gap-4 font-mono text-xs">
                      <span className="truncate">{f.name}</span>
                      <span className="shrink-0 text-muted-foreground">
                        {(f.size / 1048576).toFixed(1)} МБ
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1.5 text-xs text-muted-foreground">
                  Виберіть ті самі PDF, з яких витягали дані — вони прикріпляться до проєкту разом
                  із ним, і кожна деталь відкриватиме своє креслення.
                </p>
              )}
            </div>

            <div className="mt-3 flex items-center gap-3">
              <Button onClick={onPreview} disabled={!raw.trim() || previewMutation.isPending}>
                {previewMutation.isPending ? (
                  <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                ) : (
                  <Upload size={14} aria-hidden="true" />
                )}
                Перевірити
              </Button>
              {raw && (
                <Button variant="ghost" onClick={onReset}>
                  Очистити
                </Button>
              )}
            </div>
          </section>
        )}

        {stage === 'previewed' && preview && (
          <section className="space-y-5 rounded-xl border p-5">
            <div>
              <h2 className="text-lg font-semibold">
                {preview.creates_project
                  ? `Буде створено проєкт ${preview.project_code} — ${preview.project_name}`
                  : `Буде доповнено проєкт ${preview.project_code}`}
              </h2>
            </div>

            <ImportReport
              totals={{
                parts: preview.new_parts,
                assemblies: preview.new_assemblies,
                components: preview.new_components,
                pieces: preview.total_pieces,
                weightKg: preview.total_weight_kg,
              }}
              issues={preview.issues}
              conflicts={preview.conflicts}
              existing={{
                parts: preview.existing_parts,
                assemblies: preview.existing_assemblies,
                materials: preview.existing_materials,
              }}
              entities={{
                materials: preview.new_material_rows,
                parts: preview.new_part_rows,
                assemblies: preview.new_assembly_rows,
              }}
              extractionNotes={preview.extraction_notes}
            />

            <div className="flex items-center gap-3 border-t pt-4">
              <Button
                onClick={onCommit}
                disabled={commitMutation.isPending}
                variant={preview.has_errors ? 'destructive' : 'default'}
              >
                {commitMutation.isPending && (
                  <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                )}
                {preview.creates_project ? 'Створити проєкт' : 'Доповнити проєкт'}
                {pdfs.length > 0 && ` і прикріпити ${pdfs.length} PDF`}
              </Button>
              {preview.has_errors && (
                <span className="text-sm text-muted-foreground">
                  Арифметика не сходиться — записуйте лише якщо свідомо приймаєте ці дані.
                </span>
              )}
            </div>
          </section>
        )}

        {stage === 'committed' && committed && (
          <section className="space-y-5 rounded-xl border p-5">
            <h2 className="text-lg font-semibold">
              {committed.created_project ? 'Проєкт створено' : 'Проєкт доповнено'} —{' '}
              {committed.project_code}
            </h2>

            <ImportReport
              totals={{
                parts: committed.created_parts,
                assemblies: committed.created_assemblies,
                components: committed.created_components,
                pieces: 0,
                weightKg: '—',
              }}
              issues={committed.project_issues}
              conflicts={committed.conflicts}
              existing={{
                parts: committed.skipped_parts,
                assemblies: committed.skipped_assemblies,
                materials: committed.skipped_materials,
              }}
            />

            <div className="flex flex-wrap items-center gap-3 border-t pt-4">
              <Button
                onClick={() =>
                  navigate({
                    to: '/projects/$projectId/',
                    params: { projectId: committed.project_id },
                  })
                }
              >
                Відкрити проєкт
              </Button>
              <Button variant="outline" onClick={onNextChunk}>
                Імпортувати ще одну частину
              </Button>
            </div>
            <p className="text-sm text-muted-foreground">
              Якщо пакет був завантажений частинами — вставте наступну частину, вона додасться до
              цього ж проєкту.
            </p>
          </section>
        )}

        {drawings.progress && (
          <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 size={14} className="animate-spin" aria-hidden="true" />
            {drawings.progress.done < drawings.progress.total
              ? `Креслення: обробляю ${drawings.progress.done + 1} з ${drawings.progress.total} — ${drawings.progress.current}`
              : `Креслення: ${drawings.progress.current}`}
          </p>
        )}

        {drawings.result && (
          <div className="mt-4 rounded-xl border p-5">
            <h3 className="mb-2 flex items-center gap-2 font-semibold">
              <FileText size={16} aria-hidden="true" />
              Креслення
            </h3>
            <DrawingAttachResult result={drawings.result} />
          </div>
        )}
      </div>
    </Shell>
  )
}
