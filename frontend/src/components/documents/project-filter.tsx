import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { messages } from '@/lib/i18n/messages'
import { FolderKanban } from 'lucide-react'

export interface ProjectOption {
  id: number
  /** Short code like "P-241". Rendered mono lime in the trigger. */
  code: string
  /** Full project name (e.g. "Каркас навісу — ділянка А"). */
  name: string
}

interface ProjectFilterProps {
  value: number | null
  onChange: (id: number | null) => void
  projects: readonly ProjectOption[]
  /** Width of the trigger in pixels. Default 260 to match mockup. */
  width?: number
}

const ALL = '__all__' as const

/**
 * Project picker for document list pages. Compact (h-7) Select with the
 * folder-kanban icon prefix, matching mockup `ProjectFilter`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:467`).
 *
 * Emits `null` for "all projects". Frontend list query treats `null` as
 * the unfiltered fetch.
 */
export function ProjectFilter({ value, onChange, projects, width = 260 }: ProjectFilterProps) {
  const handle = (next: string) => {
    if (next === ALL) onChange(null)
    else onChange(Number(next))
  }

  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary">
        {messages.documents.common.projectLabel}
      </span>
      <Select value={value == null ? ALL : String(value)} onValueChange={handle}>
        <SelectTrigger size="sm" style={{ width }} data-slot="project-filter-trigger">
          <FolderKanban aria-hidden className="size-3 text-text-muted" />
          <SelectValue placeholder={messages.documents.common.projectAll} />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>{messages.documents.common.projectAll}</SelectItem>
          {projects.map((p) => (
            <SelectItem key={p.id} value={String(p.id)}>
              <span className="inline-flex items-baseline gap-2">
                <span className="font-mono text-xs font-semibold text-accent">{p.code}</span>
                <span className="text-xs text-text-secondary">{p.name}</span>
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
