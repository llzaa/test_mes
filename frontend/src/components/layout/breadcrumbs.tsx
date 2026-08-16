import { useMatches } from '@tanstack/react-router'
import { ChevronRight } from 'lucide-react'

type RouteMatch = ReturnType<typeof useMatches>[number]
type CrumbValue = string | ((match: RouteMatch) => string)

interface Crumb {
  label: string
  pathname: string
}

export function Breadcrumbs() {
  const matches = useMatches()
  const crumbs: Crumb[] = []

  for (const m of matches) {
    const sd = m.staticData as { crumb?: CrumbValue } | undefined
    if (!sd?.crumb) continue
    const label = typeof sd.crumb === 'function' ? sd.crumb(m) : sd.crumb
    crumbs.push({ label, pathname: m.pathname })
  }

  if (crumbs.length === 0) return null

  return (
    <nav aria-label="Шлях навігації" className="flex items-center gap-1.5 text-sm">
      {crumbs.map((c, i) => (
        <div key={c.pathname} className="flex items-center gap-1.5">
          {i > 0 && <ChevronRight size={14} className="text-muted-foreground" />}
          <span className={i === crumbs.length - 1 ? 'text-foreground' : 'text-muted-foreground'}>
            {c.label}
          </span>
        </div>
      ))}
    </nav>
  )
}
