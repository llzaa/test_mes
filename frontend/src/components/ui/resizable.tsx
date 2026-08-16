import { cn } from '@/lib/utils'
import { GripVertical } from 'lucide-react'
import type { ComponentProps } from 'react'
import * as ResizablePrimitive from 'react-resizable-panels'

/**
 * Thin shadcn-style wrappers around `react-resizable-panels` primitives.
 *
 * Used by the nomenclature page to render a tree-on-left + inspector-on-right
 * layout where the user can drag the divider to resize. Persisting the layout
 * is done by `<ResizablePanelGroup autoSaveId="…">` (writes to localStorage
 * under the key `react-resizable-panels:<id>`).
 */
export function ResizablePanelGroup({
  className,
  ...props
}: ComponentProps<typeof ResizablePrimitive.PanelGroup>) {
  return (
    <ResizablePrimitive.PanelGroup
      data-slot="resizable-panel-group"
      className={cn('flex h-full w-full data-[panel-group-direction=vertical]:flex-col', className)}
      {...props}
    />
  )
}

export const ResizablePanel = ResizablePrimitive.Panel

export function ResizableHandle({
  withHandle,
  className,
  ...props
}: ComponentProps<typeof ResizablePrimitive.PanelResizeHandle> & { withHandle?: boolean }) {
  return (
    <ResizablePrimitive.PanelResizeHandle
      data-slot="resizable-handle"
      className={cn(
        'relative flex w-px items-center justify-center bg-border-light transition-colors hover:bg-accent focus-visible:bg-accent data-[panel-group-direction=vertical]:h-px data-[panel-group-direction=vertical]:w-full',
        className,
      )}
      {...props}
    >
      {withHandle && (
        <div className="z-10 flex h-6 w-3 items-center justify-center rounded-sm border border-border bg-secondary">
          <GripVertical size={10} className="text-muted-foreground" aria-hidden />
        </div>
      )}
    </ResizablePrimitive.PanelResizeHandle>
  )
}
