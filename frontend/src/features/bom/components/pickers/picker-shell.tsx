import { Check, ChevronsUpDown, X } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandLoading,
} from '@/components/ui/command'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'

/**
 * Generic combobox shell used by every FK picker on the BOM nomenclature
 * forms (Material / Unit / Group / DrawingSheet). Wraps cmdk's Command
 * primitive inside a Radix Popover and exposes a small, generic API so the
 * concrete pickers stay thin wrappers — no business logic here.
 *
 * Filtering is delegated to the caller (`shouldFilter={false}`): pickers that
 * hit the backend pass `q` through `useQuery`; pickers that filter
 * client-side compute a `filtered` array before passing `items`. Either way,
 * cmdk renders exactly what it receives.
 *
 * The clear button is a real `<button type="button">` rendered as an
 * absolute-positioned sibling of the trigger Button (a button-inside-button
 * is invalid HTML and breaks keyboard a11y). `e.stopPropagation()` prevents
 * the popover from toggling when the clear is activated.
 */
export interface PickerShellProps<T> {
  value: number | null
  onChange: (id: number | null) => void
  /** Items to render — caller filters via search if needed. */
  items: readonly T[]
  /** Stable id extractor. */
  toId: (item: T) => number
  /** Display label (line 1). */
  toLabel: (item: T) => string
  /** Optional secondary line (line 2, mono small text). */
  toSubLabel?: (item: T) => string | undefined
  /**
   * Optional indent depth (0-based) — when provided, the row gets a
   * left padding proportional to depth so hierarchical sources (e.g.
   * NomenclatureGroup tree) read visually as a tree. Returns 0 when
   * absent.
   */
  toDepth?: (item: T) => number
  /** Search query — caller manages debounce. */
  search: string
  onSearchChange: (q: string) => void
  /** Loading flag from caller's query. */
  isLoading?: boolean
  placeholder?: string
  emptyMessage?: string
  disabled?: boolean
  /** Optional aria-label for the clear button (i18n). */
  clearLabel?: string
  /**
   * Forwarded to the combobox trigger. Pair with a `<Label htmlFor={id}>`
   * in T13's RHF forms so click-the-label focuses the picker.
   */
  id?: string
  /** Forwarded to the combobox trigger (RHF/native form integration). */
  name?: string
}

export function PickerShell<T>({
  value,
  onChange,
  items,
  toId,
  toLabel,
  toSubLabel,
  toDepth,
  search,
  onSearchChange,
  isLoading,
  placeholder,
  emptyMessage,
  disabled,
  clearLabel,
  id,
  name,
}: PickerShellProps<T>) {
  const [open, setOpen] = useState(false)
  const selected = value !== null ? items.find((it) => toId(it) === value) : undefined
  const selectedLabel = selected ? toLabel(selected) : ''
  const showClear = value !== null && !disabled

  return (
    <div className="relative">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            id={id}
            name={name}
            type="button"
            variant="outline"
            // biome-ignore lint/a11y/useSemanticElements: WAI-ARIA combobox pattern (button[role=combobox] + listbox popup) is the correct shape for typeahead pickers. Native <select> can't host cmdk's filter UI.
            role="combobox"
            aria-expanded={open}
            aria-label={placeholder}
            disabled={disabled}
            className={cn('w-full justify-between font-normal', showClear && 'pr-14')}
          >
            <span className={cn('truncate text-left', !selected && 'text-muted-foreground')}>
              {selected ? selectedLabel : (placeholder ?? 'Виберіть…')}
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
            <CommandInput placeholder="Пошук…" value={search} onValueChange={onSearchChange} />
            <CommandList>
              {isLoading ? (
                <CommandLoading>Завантаження…</CommandLoading>
              ) : items.length === 0 ? (
                <CommandEmpty>{emptyMessage ?? 'Не знайдено'}</CommandEmpty>
              ) : (
                <CommandGroup>
                  {items.map((item) => {
                    const id = toId(item)
                    const isSelected = id === value
                    const sub = toSubLabel?.(item)
                    const depth = toDepth?.(item) ?? 0
                    return (
                      <CommandItem
                        key={id}
                        value={String(id)}
                        onSelect={() => {
                          onChange(id)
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
                        {depth > 0 && (
                          <span
                            aria-hidden
                            className="-mr-1 inline-block shrink-0 text-muted-foreground/40 font-mono text-xs"
                            style={{ paddingLeft: depth * 14 }}
                          >
                            └
                          </span>
                        )}
                        <div className="flex min-w-0 flex-col">
                          <span className="truncate">{toLabel(item)}</span>
                          {sub ? (
                            <span className="truncate font-mono text-xs text-muted-foreground">
                              {sub}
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
          // Sit just left of the chevron inside the trigger's right padding.
          className="absolute right-7 top-1/2 -translate-y-1/2 inline-flex size-5 items-center justify-center rounded-sm text-muted-foreground hover:bg-secondary hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50 outline-none"
          onClick={(e) => {
            e.stopPropagation()
            onChange(null)
          }}
          // Keep keyboard activation from bubbling up to the popover trigger.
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
