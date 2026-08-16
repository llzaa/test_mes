import { Badge } from '@/components/ui/badge'
import type { ConflictOut } from '@/lib/api/generated/types.ts/conflictOut'
import type { EntityOut } from '@/lib/api/generated/types.ts/entityOut'
import type { IssueOut } from '@/lib/api/generated/types.ts/issueOut'
import { AlertTriangle, ChevronRight, CircleAlert, CircleCheck, Info } from 'lucide-react'
import { useState } from 'react'

/**
 * Verdict on an import, before or after it is written.
 *
 * Three states, and the middle one carries the weight. Errors mean the package
 * contradicts itself — the piece counts printed on the detail sheets disagree
 * with what the assembly specs add up to, or a mark's declared mass does not
 * match its components. Warnings mean a check could not run at all, which is
 * not the same as passing: nothing vouches for those rows.
 *
 * Every row opens: a bare "6 vs 24" says something is wrong, the breakdown
 * underneath says which marks produced the 24, and the extractor's own note
 * says which table it read the 6 from. That is usually enough to tell a
 * misread number from a drawing that contradicts itself.
 */

export type Totals = {
  parts: number
  assemblies: number
  components: number
  pieces: number
  weightKg: string
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-card px-4 py-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 font-mono text-lg tabular-nums">{value}</div>
    </div>
  )
}

function IssueRow({ issue }: { issue: IssueOut }) {
  const [open, setOpen] = useState(false)
  const expandable = (issue.details?.length ?? 0) > 0 || Boolean(issue.note)

  return (
    <>
      <tr className="border-b last:border-0">
        <td className="py-2 pr-2 align-top">
          {expandable && (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              aria-label={open ? 'Згорнути' : 'Показати, звідки взялося'}
              className="text-muted-foreground transition-transform hover:text-foreground"
              style={{ transform: open ? 'rotate(90deg)' : undefined }}
            >
              <ChevronRight size={14} aria-hidden="true" />
            </button>
          )}
        </td>
        <td className="py-2 pr-4 align-top font-medium whitespace-nowrap">{issue.ref}</td>
        <td className="py-2 pr-4 align-top text-muted-foreground">{issue.message}</td>
        <td className="py-2 pr-4 align-top font-mono tabular-nums">{issue.expected ?? '—'}</td>
        <td className="py-2 align-top font-mono tabular-nums">{issue.actual ?? '—'}</td>
      </tr>
      {open && (
        <tr className="border-b last:border-0 bg-muted/30">
          <td />
          <td colSpan={4} className="py-3 pr-4">
            {issue.details && issue.details.length > 0 && (
              <>
                <div className="mb-1 text-xs font-medium text-muted-foreground">
                  Звідки взялася величина «за складом»
                </div>
                <ul className="mb-3 space-y-0.5 font-mono text-xs">
                  {issue.details.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </>
            )}
            {issue.note && (
              <div className="flex gap-2 rounded-md border border-dashed p-2.5 text-xs">
                <Info size={14} aria-hidden="true" className="mt-0.5 shrink-0" />
                <div>
                  <div className="mb-0.5 font-medium">Що каже розбір креслення</div>
                  <p className="text-muted-foreground">{issue.note}</p>
                </div>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  )
}

function IssueTable({ issues }: { issues: IssueOut[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th className="w-6 py-2" />
            <th className="py-2 pr-4 font-medium">Об'єкт</th>
            <th className="py-2 pr-4 font-medium">Що не так</th>
            <th className="py-2 pr-4 font-medium">На кресленні</th>
            <th className="py-2 font-medium">За складом</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((issue) => (
            <IssueRow key={`${issue.kind}-${issue.ref}`} issue={issue} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function EntityList({ title, rows }: { title: string; rows: EntityOut[] }) {
  if (rows.length === 0) return null
  return (
    <details className="rounded-lg border p-4">
      <summary className="cursor-pointer text-sm font-medium">
        {title}: {rows.length}
      </summary>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} className="border-b last:border-0">
                <td className="py-1.5 pr-4 font-mono text-xs whitespace-nowrap">{row.key}</td>
                <td className="py-1.5 pr-4">{row.name}</td>
                <td className="py-1.5 text-xs text-muted-foreground">{row.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function ConflictTable({ conflicts }: { conflicts: ConflictOut[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th className="py-2 pr-4 font-medium">Об'єкт</th>
            <th className="py-2 pr-4 font-medium">Поле</th>
            <th className="py-2 pr-4 font-medium">У базі</th>
            <th className="py-2 font-medium">У файлі</th>
          </tr>
        </thead>
        <tbody>
          {conflicts.map((c) => (
            <tr key={`${c.ref}-${c.field}`} className="border-b last:border-0">
              <td className="py-2 pr-4 font-medium whitespace-nowrap">{c.ref}</td>
              <td className="py-2 pr-4 font-mono text-xs">{c.field}</td>
              <td className="py-2 pr-4 font-mono tabular-nums">{c.stored}</td>
              <td className="py-2 font-mono tabular-nums">{c.incoming}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ImportReport({
  totals,
  issues,
  conflicts,
  existing,
  entities,
  extractionNotes,
}: {
  totals: Totals
  issues: IssueOut[]
  conflicts: ConflictOut[]
  existing?: { parts: number; assemblies: number; materials: number }
  entities?: { materials: EntityOut[]; parts: EntityOut[]; assemblies: EntityOut[] }
  extractionNotes?: string[]
}) {
  const errors = issues.filter((i) => i.severity === 'error')
  const warnings = issues.filter((i) => i.severity === 'warning')

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Tile label="Деталей" value={String(totals.parts)} />
        <Tile label="Марок" value={String(totals.assemblies)} />
        <Tile label="Зв'язків BOM" value={String(totals.components)} />
        <Tile label="Штук усього" value={String(totals.pieces)} />
        <Tile label="Маса, кг" value={totals.weightKg} />
      </div>

      {existing && existing.parts + existing.assemblies + existing.materials > 0 && (
        <p className="text-sm text-muted-foreground">
          Уже є в проєкті і буде пропущено: {existing.materials} матеріалів, {existing.parts}{' '}
          деталей, {existing.assemblies} марок.
        </p>
      )}

      {entities && (
        <div className="space-y-2">
          <EntityList title="Буде створено матеріалів" rows={entities.materials} />
          <EntityList title="Буде створено деталей" rows={entities.parts} />
          <EntityList title="Буде створено марок" rows={entities.assemblies} />
        </div>
      )}

      {errors.length > 0 ? (
        <section>
          <h3 className="mb-2 flex items-center gap-2 font-semibold text-destructive">
            <CircleAlert size={16} aria-hidden="true" />
            Не сходиться: {errors.length}
            <Badge variant="destructive">записувати не можна</Badge>
          </h3>
          <p className="mb-3 text-sm text-muted-foreground">
            Кількості або маси в кресленні суперечать одні одним. Розгорніть рядок, щоб побачити, з
            яких марок склалася величина і що про це каже розбір креслення.
          </p>
          <IssueTable issues={errors} />
        </section>
      ) : (
        <p className="flex items-center gap-2 text-sm font-medium text-emerald-600 dark:text-emerald-400">
          <CircleCheck size={16} aria-hidden="true" />
          Арифметика сходиться: кількості й маси звірені
        </p>
      )}

      {conflicts.length > 0 && (
        <section>
          <h3 className="mb-2 flex items-center gap-2 font-semibold">
            <AlertTriangle size={16} aria-hidden="true" />
            Розбіжності з наявними даними: {conflicts.length}
          </h3>
          <p className="mb-3 text-sm text-muted-foreground">
            Ці записи вже є в базі з іншими значеннями. Вони <strong>не будуть змінені</strong> — на
            них можуть посилатися наряди і склад.
          </p>
          <ConflictTable conflicts={conflicts} />
        </section>
      )}

      {warnings.length > 0 && (
        <details className="rounded-lg border p-4">
          <summary className="cursor-pointer text-sm font-medium">
            Не вдалося перевірити: {warnings.length}
          </summary>
          <p className="mt-2 mb-3 text-sm text-muted-foreground">
            Для цих рядків бракує другого джерела для звірки — дані можуть бути правильні, але ніщо
            цього не підтверджує.
          </p>
          <IssueTable issues={warnings} />
        </details>
      )}

      {extractionNotes && extractionNotes.length > 0 && (
        <details className="rounded-lg border border-dashed p-4">
          <summary className="cursor-pointer text-sm font-medium">
            Зауваження від розбору креслення: {extractionNotes.length}
          </summary>
          <p className="mt-2 mb-3 text-sm text-muted-foreground">
            Те, що помітив розбір комплекту і що не стосується конкретного рядка — пропущені аркуші,
            конфлікти марок сталі, вигадані номери позицій.
          </p>
          <ul className="space-y-2 text-sm text-muted-foreground">
            {extractionNotes.map((note) => (
              <li key={note} className="border-l-2 pl-3">
                {note}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
