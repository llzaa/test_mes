import {
  CommandEmpty as CommandEmptyPrimitive,
  CommandGroup as CommandGroupPrimitive,
  CommandInput as CommandInputPrimitive,
  CommandItem as CommandItemPrimitive,
  CommandList as CommandListPrimitive,
  CommandLoading as CommandLoadingPrimitive,
  Command as CommandPrimitive,
  CommandSeparator as CommandSeparatorPrimitive,
} from 'cmdk'
import { Search } from 'lucide-react'
import type * as React from 'react'

import { cn } from '@/lib/utils'

/**
 * Hand-rolled cmdk wrapper following the project's `data-slot` + `radix-ui`
 * meta-package convention (see `popover.tsx`). Stock shadcn CLI emits
 * `@radix-ui/react-*` direct imports + a Dialog mode we don't need yet.
 *
 * The PickerShell uses `<Command shouldFilter={false} />` because callers
 * already filter server-side via the `q` query param, or client-side over a
 * memoised list. Leaving cmdk's default fuzzy filter on would double-filter.
 */
function Command({ className, ...props }: React.ComponentProps<typeof CommandPrimitive>) {
  return (
    <CommandPrimitive
      data-slot="command"
      className={cn(
        'flex h-full w-full flex-col overflow-hidden rounded-md bg-popover text-popover-foreground',
        className,
      )}
      {...props}
    />
  )
}

function CommandInput({ className, ...props }: React.ComponentProps<typeof CommandInputPrimitive>) {
  return (
    <div
      data-slot="command-input-wrapper"
      className="flex h-9 items-center gap-2 border-b border-input px-3"
      // cmdk searches its descendants for the input wrapper via this attribute.
      cmdk-input-wrapper=""
    >
      <Search className="size-4 shrink-0 opacity-50" aria-hidden />
      <CommandInputPrimitive
        data-slot="command-input"
        // The popover already provides a clear visual frame, and the
        // wrapper has its own border-b under the input — the global lime
        // focus ring (theme.css `:where(input):focus-visible`) on top of
        // that reads as a stray green halo. Override with a transparent
        // shadow + border so focus is implied by the caret instead.
        className={cn(
          'flex h-9 w-full rounded-md bg-transparent py-2 text-sm outline-hidden placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50 focus-visible:!border-transparent focus-visible:!shadow-none',
          className,
        )}
        {...props}
      />
    </div>
  )
}

function CommandList({ className, ...props }: React.ComponentProps<typeof CommandListPrimitive>) {
  return (
    <CommandListPrimitive
      data-slot="command-list"
      className={cn('max-h-[300px] overflow-x-hidden overflow-y-auto', className)}
      {...props}
    />
  )
}

function CommandEmpty({ className, ...props }: React.ComponentProps<typeof CommandEmptyPrimitive>) {
  return (
    <CommandEmptyPrimitive
      data-slot="command-empty"
      className={cn('py-6 text-center text-sm text-muted-foreground', className)}
      {...props}
    />
  )
}

function CommandGroup({ className, ...props }: React.ComponentProps<typeof CommandGroupPrimitive>) {
  return (
    <CommandGroupPrimitive
      data-slot="command-group"
      className={cn(
        'overflow-hidden p-1 text-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground',
        className,
      )}
      {...props}
    />
  )
}

function CommandItem({ className, ...props }: React.ComponentProps<typeof CommandItemPrimitive>) {
  return (
    <CommandItemPrimitive
      data-slot="command-item"
      // cmdk sets `data-selected=true` on the keyboard-focused row (which
      // is the FIRST row by default the moment the popover opens). Using
      // `bg-accent` (= lime #aeea00) for that fills the entire row in
      // saturated green and feels overstated; switch to the `bg-secondary`
      // hover surface that the rest of MES (Button ghost/outline, dropdown
      // items) already uses for focus/hover tinting.
      className={cn(
        "relative flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5 text-sm outline-hidden data-[disabled=true]:pointer-events-none data-[selected=true]:bg-secondary data-[selected=true]:text-foreground data-[disabled=true]:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
        className,
      )}
      {...props}
    />
  )
}

function CommandSeparator({
  className,
  ...props
}: React.ComponentProps<typeof CommandSeparatorPrimitive>) {
  return (
    <CommandSeparatorPrimitive
      data-slot="command-separator"
      className={cn('-mx-1 h-px bg-border', className)}
      {...props}
    />
  )
}

function CommandLoading({
  className,
  ...props
}: React.ComponentProps<typeof CommandLoadingPrimitive>) {
  return (
    <CommandLoadingPrimitive
      data-slot="command-loading"
      className={cn('py-6 text-center text-sm text-muted-foreground', className)}
      {...props}
    />
  )
}

export {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandLoading,
  CommandSeparator,
}
