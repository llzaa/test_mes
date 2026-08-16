import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Combobox } from '@base-ui-components/react/combobox'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { Check, ChevronsUpDown } from 'lucide-react'
import { projectsListQuery } from '../queries/projects-query'

interface ProjectSwitcherProps {
  activeProjectId?: number
  /**
   * Override navigation on selection. When provided, the switcher calls this
   * with the chosen project id instead of navigating to its dashboard — used
   * by report pages that keep the project in a `?project_id=` query param.
   */
  onSelectProject?: (projectId: number) => void
}

/**
 * Combobox-driven project switcher mounted inside the project-scoped Sidebar.
 *
 * Choice of primitive — Base UI `@base-ui-components/react/combobox` (Path A
 * from T2.6 plan): API surface in `1.0.0-rc.0` covers every piece we need
 * (Root with generic value, Trigger, Input, Popup, Positioner, List, Item,
 * ItemIndicator) with anchor positioning built in. cmdk + popover would force
 * us to compose two libraries; a plain `<select>` skips the search-typing
 * pattern the design reference calls for.
 *
 * Item values are full `ProjectSchema` objects so we can render `code` and
 * `name` separately. Base UI's default fallback (`{value, label}` shape)
 * doesn't apply, hence the explicit `itemToStringLabel` returning
 * `"${code} ${name}"` — covers users typing either code or name.
 *
 * Selection drives navigation rather than a controlled value: the active
 * project is whatever the URL says, so we listen for `onValueChange` and
 * push to `/projects/$projectId`. The current value passed to Root is the
 * derived `active` row, keeping the trigger label / item indicator in sync
 * with the route without a separate piece of local state.
 */
export function ProjectSwitcher({ activeProjectId, onSelectProject }: ProjectSwitcherProps) {
  const { data: projects = [] } = useQuery(projectsListQuery())
  const navigate = useNavigate()
  const active = projects.find((p) => p.id === activeProjectId) ?? null

  return (
    <Combobox.Root<ProjectSchema | null>
      items={projects as ProjectSchema[]}
      value={active}
      onValueChange={(value) => {
        if (!value) return
        if (onSelectProject) {
          onSelectProject(value.id)
        } else {
          navigate({ to: '/projects/$projectId/', params: { projectId: value.id } })
        }
      }}
      itemToStringLabel={(item) => (item ? `${item.code} ${item.name}` : '')}
      itemToStringValue={(item) => (item ? String(item.id) : '')}
      isItemEqualToValue={(a, b) => a?.id === b?.id}
    >
      <Combobox.Trigger
        aria-label="Перемикач проєктів"
        className={cn(
          'flex h-9 w-full items-center justify-between gap-2 rounded-md',
          'border border-border bg-secondary px-2.5 text-xs',
          'transition-colors hover:bg-[var(--bg-row-hover)] hover:border-border-strong',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
          'data-[popup-open]:bg-[var(--bg-row-hover)] data-[popup-open]:border-border-strong',
        )}
      >
        <Combobox.Value>
          {(value: ProjectSchema | null) =>
            value ? (
              <span className="flex min-w-0 items-center gap-1.5">
                <span className="font-mono font-semibold uppercase tracking-wider">
                  {value.code}
                </span>
                <span className="truncate text-muted-foreground">{value.name}</span>
              </span>
            ) : (
              <span className="text-muted-foreground">
                {messages.projects.switcher.selectPrompt}
              </span>
            )
          }
        </Combobox.Value>
        <ChevronsUpDown size={14} className="shrink-0 text-muted-foreground" />
      </Combobox.Trigger>
      <Combobox.Portal>
        <Combobox.Positioner sideOffset={4} className="z-50 outline-none">
          <Combobox.Popup
            className={cn(
              'flex max-h-[min(var(--available-height),320px)] w-[var(--anchor-width)] min-w-[200px] flex-col',
              'overflow-hidden rounded-md border border-border bg-popover text-popover-foreground shadow-md',
              'origin-[var(--transform-origin)] outline-none',
            )}
          >
            <div className="border-b border-border p-1.5">
              <Combobox.Input
                placeholder={messages.projects.switcher.placeholder}
                className={cn(
                  'h-7 w-full rounded bg-background px-2 text-xs',
                  'placeholder:text-muted-foreground',
                  'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring',
                )}
              />
            </div>
            {/* Base UI keeps the live-region <div> mounted even when items
                exist (children become null) so the `py-3` still allocated
                ~24px of dead space inside the popover. `empty:hidden`
                folds it back the moment the live region clears. */}
            <Combobox.Empty className="px-2 py-3 text-center text-xs text-muted-foreground empty:hidden">
              {messages.projects.switcher.notFound}
            </Combobox.Empty>
            <Combobox.List className="overflow-y-auto p-1">
              {(item: ProjectSchema) => (
                <Combobox.Item
                  key={item.id}
                  value={item}
                  className={cn(
                    'flex cursor-pointer select-none items-center gap-2 rounded px-2 py-1.5 text-xs',
                    'data-[highlighted]:bg-secondary data-[highlighted]:text-foreground',
                    'data-[selected]:font-medium',
                  )}
                >
                  <Combobox.ItemIndicator className="flex w-3.5 shrink-0 items-center justify-center">
                    <Check size={12} />
                  </Combobox.ItemIndicator>
                  <span className="font-mono font-semibold uppercase tracking-wider">
                    {item.code}
                  </span>
                  <span className="truncate text-muted-foreground">{item.name}</span>
                </Combobox.Item>
              )}
            </Combobox.List>
          </Combobox.Popup>
        </Combobox.Positioner>
      </Combobox.Portal>
    </Combobox.Root>
  )
}
