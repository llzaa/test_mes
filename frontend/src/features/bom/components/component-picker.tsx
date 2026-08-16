import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Check, ChevronsUpDown, X } from 'lucide-react'
import { Suspense, useMemo, useState } from 'react'
import { ErrorBoundary } from 'react-error-boundary'

import { type ComponentCandidate, componentCandidatesQuery } from '../queries/pickers-queries'

export interface ComponentPickerValue {
  kind: 'DET' | 'ASM'
  id: number
}

interface ComponentPickerProps {
  projectId: number
  /** Hide this Assembly from the candidate list — typically the parent Asm being edited. */
  excludeAsmId?: number
  value: ComponentPickerValue | null
  onChange: (next: ComponentPickerValue | null) => void
  disabled?: boolean
  placeholder?: string
  id?: string
  /** aria-label for the clear button — i18n hookable. */
  clearLabel?: string
}

/**
 * Pure filter helper extracted for unit-testability. Excludes the parent
 * Assembly (kind=ASM only — DET ids may collide with ASM ids since they
 * come from independent autoincrement sequences). Search is case-folded
 * with `uk-UA` locale so cyrillic comparisons behave correctly.
 */
export function applyComponentFilter(
  candidates: readonly ComponentCandidate[],
  excludeAsmId: number | undefined,
  search: string,
): ComponentCandidate[] {
  const visible = candidates.filter((c) => !(c.kind === 'ASM' && c.id === excludeAsmId))
  const q = search.trim().toLocaleLowerCase('uk-UA')
  if (!q) return visible
  return visible.filter(
    (c) =>
      c.code.toLocaleLowerCase('uk-UA').includes(q) ||
      c.name.toLocaleLowerCase('uk-UA').includes(q),
  )
}

/**
 * Combobox for picking a Part or Assembly within the current project.
 * Excludes the parent Assembly (cycle guard, UI-side). Renders kind-prefix
 * in each option label so operators can scan ASM vs DET at a glance:
 *   "[DET] D-36 · …" / "[ASM] К1-1 · Каркас".
 *
 * Suspense boundary wraps `useSuspenseQuery` so the picker shows a disabled
 * placeholder trigger while candidates load. ErrorBoundary keeps the form
 * rendering even if the catalog query fails.
 *
 * Built as a self-contained combobox rather than reusing `PickerShell`
 * because PickerShell's value type is `number | null` — our selection is
 * composite `{kind, id} | null`, and Part/Assembly ids come from
 * independent sequences and may collide.
 */
export function ComponentPicker(props: ComponentPickerProps) {
  return (
    <ErrorBoundary
      fallback={
        <Button variant="outline" disabled className="w-full justify-between font-normal">
          <span className="text-muted-foreground">Не вдалося завантажити</span>
        </Button>
      }
    >
      <Suspense
        fallback={
          <Button
            variant="outline"
            disabled
            className="w-full justify-between font-normal"
            aria-busy="true"
          >
            <span className="text-muted-foreground">Завантаження…</span>
          </Button>
        }
      >
        <Inner {...props} />
      </Suspense>
    </ErrorBoundary>
  )
}

function Inner({
  projectId,
  excludeAsmId,
  value,
  onChange,
  disabled,
  placeholder,
  id,
  clearLabel,
}: ComponentPickerProps) {
  const { data: candidates } = useSuspenseQuery(componentCandidatesQuery(projectId))
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')

  const filtered = useMemo(
    () => applyComponentFilter(candidates, excludeAsmId, search),
    [candidates, excludeAsmId, search],
  )

  const selected = value
    ? (candidates.find((c) => c.kind === value.kind && c.id === value.id) ?? null)
    : null

  const showClear = value !== null && !disabled

  return (
    <div className="relative">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            id={id}
            type="button"
            variant="outline"
            // biome-ignore lint/a11y/useSemanticElements: WAI-ARIA combobox pattern (button[role=combobox] + listbox popup) is the correct shape for typeahead pickers.
            role="combobox"
            aria-expanded={open}
            aria-label={placeholder ?? 'Виберіть деталь або вузол…'}
            disabled={disabled}
            className={cn('w-full justify-between font-normal', showClear && 'pr-14')}
          >
            <span className={cn('truncate text-left', !selected && 'text-muted-foreground')}>
              {selected
                ? `[${selected.kind}] ${selected.code}${
                    selected.name && selected.name !== selected.code ? ` · ${selected.name}` : ''
                  }`
                : (placeholder ?? 'Виберіть деталь або вузол…')}
            </span>
            <ChevronsUpDown className="ml-2 size-3.5 shrink-0 opacity-50" aria-hidden />
          </Button>
        </PopoverTrigger>
        <PopoverContent
          className="w-[var(--radix-popover-trigger-width)] p-0"
          align="start"
          sideOffset={4}
        >
          <Command shouldFilter={false}>
            <CommandInput placeholder="Пошук…" value={search} onValueChange={setSearch} />
            <CommandList>
              {filtered.length === 0 ? (
                <CommandEmpty>Не знайдено</CommandEmpty>
              ) : (
                <CommandGroup>
                  {filtered.map((c) => {
                    const key = `${c.kind}:${c.id}`
                    const isSelected = value !== null && value.kind === c.kind && value.id === c.id
                    return (
                      <CommandItem
                        key={key}
                        value={key}
                        onSelect={() => {
                          onChange({ kind: c.kind, id: c.id })
                          setOpen(false)
                        }}
                      >
                        <Check
                          className={cn(
                            'size-4 shrink-0',
                            isSelected ? 'opacity-100' : 'opacity-0',
                          )}
                          aria-hidden
                        />
                        <div className="flex min-w-0 flex-col">
                          <span className="truncate">
                            <span className="font-mono text-xs text-muted-foreground">
                              [{c.kind}]
                            </span>{' '}
                            {c.code}
                          </span>
                          {c.name && c.name !== c.code ? (
                            <span className="truncate font-mono text-xs text-muted-foreground">
                              {c.name}
                            </span>
                          ) : null}
                        </div>
                      </CommandItem>
                    )
                  })}
                </CommandGroup>
              )}
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {showClear ? (
        <button
          type="button"
          aria-label={clearLabel ?? 'Очистити'}
          className="absolute right-7 top-1/2 -translate-y-1/2 inline-flex size-5 items-center justify-center rounded-sm text-muted-foreground hover:bg-secondary hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 outline-none"
          onClick={(e) => {
            e.stopPropagation()
            onChange(null)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.stopPropagation()
            }
          }}
        >
          <X className="size-3.5" aria-hidden />
        </button>
      ) : null}
    </div>
  )
}
