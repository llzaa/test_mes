import { Check, Filter, X } from 'lucide-react'
import { useState } from 'react'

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
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'

export interface MultiSelectOption {
  value: number
  label: string
  hint?: string
}

interface Props {
  /** Trigger placeholder + aria-label (e.g. "Склад"). */
  label: string
  options: MultiSelectOption[]
  selected: readonly number[]
  onChange: (next: number[]) => void
  disabled?: boolean
  /** Popover width utility class. */
  contentWidth?: string
}

/**
 * Canonical multi-select filter — Button(outline) trigger + Popover + Command.
 * Mirrors the deficits filter dropdown so all filter controls share one look.
 * Selected count shown in the trigger; active state highlights the border.
 */
export function MultiSelectFilter({
  label,
  options,
  selected,
  onChange,
  disabled,
  contentWidth = 'w-[300px]',
}: Props) {
  const [open, setOpen] = useState(false)
  const selectedSet = new Set(selected)

  const toggle = (value: number) => {
    const next = new Set(selectedSet)
    if (next.has(value)) next.delete(value)
    else next.add(value)
    onChange([...next])
  }

  const triggerLabel =
    selectedSet.size === 0
      ? label
      : selectedSet.size === 1
        ? (options.find((o) => o.value === [...selectedSet][0])?.label ?? label)
        : `${label}: ${selectedSet.size}`

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-label={label}
          disabled={disabled || options.length === 0}
          className={cn(selectedSet.size > 0 && 'border-primary text-primary')}
        >
          <Filter size={14} />
          <span className="max-w-[200px] truncate">{triggerLabel}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent className={cn(contentWidth, 'p-0')} align="start" sideOffset={4}>
        <Command>
          <CommandInput placeholder={`${messages.common.search}…`} />
          <CommandList>
            <CommandEmpty>{messages.common.noData}</CommandEmpty>
            <CommandGroup>
              {options.map((opt) => {
                const isSelected = selectedSet.has(opt.value)
                return (
                  <CommandItem
                    key={opt.value}
                    value={`${opt.label} ${opt.hint ?? ''}`}
                    onSelect={() => toggle(opt.value)}
                  >
                    <Check
                      className={cn('size-4 shrink-0', isSelected ? 'opacity-100' : 'opacity-0')}
                      aria-hidden
                    />
                    <span className="truncate">{opt.label}</span>
                    {opt.hint && (
                      <span className="ml-2 truncate text-xs text-muted-foreground">
                        {opt.hint}
                      </span>
                    )}
                  </CommandItem>
                )
              })}
            </CommandGroup>
          </CommandList>
        </Command>
        {selectedSet.size > 0 && (
          <div className="flex justify-end border-t border-border p-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange([])}>
              <X size={12} /> {messages.reports.filters.reset}
            </Button>
          </div>
        )}
      </PopoverContent>
    </Popover>
  )
}
