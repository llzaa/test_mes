import { ChevronRight } from 'lucide-react'

interface Props {
  path: readonly string[]
  title: string
}

/**
 * Breadcrumb-chips renderer for a cycle_path response. Pass to sonner via
 *   toast.error(<CycleErrorChips path={...} title={...} />, { duration: 8000 }).
 *
 * Chips are colored with the destructive token (`border-destructive/40` /
 * `bg-destructive/10`); arrows are muted-foreground. Codes can repeat in a
 * cycle (descendant appears at both ends), so the React key is composed
 * from `${code}-${index}` to disambiguate.
 *
 * The title is rendered as a label sibling to keep the chips on their own
 * line — sonner renders our node directly inside its toast frame, so the
 * outer `<div>` gives us layout control.
 */
export function CycleErrorChips({ path, title }: Props) {
  return (
    <div className="space-y-1">
      <span className="text-sm font-medium">{title}:</span>
      <div className="flex flex-wrap items-center gap-1">
        {path.map((code, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: codes can repeat in a cycle path; index disambiguates
          <span key={`${code}-${i}`} className="contents">
            <span className="rounded border border-destructive/40 bg-destructive/10 px-1.5 py-0.5 font-mono text-2xs">
              {code}
            </span>
            {i < path.length - 1 ? (
              <ChevronRight size={12} className="text-muted-foreground" aria-hidden />
            ) : null}
          </span>
        ))}
      </div>
    </div>
  )
}
