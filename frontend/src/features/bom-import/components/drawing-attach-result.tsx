import type { AttachResult } from '../api/use-attach-drawings'

/** What the uploaded drawings turned into, and what found no home. */
export function DrawingAttachResult({ result }: { result: AttachResult }) {
  return (
    <div className="space-y-2 text-sm">
      <p>
        Завантажено файлів: <strong>{result.files}</strong>, аркушів:{' '}
        <strong>{result.sheets}</strong>. Прив’язано деталей: <strong>{result.linkedParts}</strong>,
        марок: <strong>{result.linkedAssemblies}</strong>.
      </p>
      {result.unmatched.length > 0 && (
        <details className="rounded-lg border p-3">
          <summary className="cursor-pointer font-medium">
            Не знайшли сторінку: {result.unmatched.length}
          </summary>
          <p className="mt-2 text-xs text-muted-foreground">
            Імпорт назвав для них файл і сторінку, але такої сторінки серед завантажених немає —
            найімовірніше цей файл ще не завантажено.
          </p>
          <ul className="mt-2 space-y-1 font-mono text-xs text-muted-foreground">
            {result.unmatched.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
