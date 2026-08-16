'use client'

import { type VariantProps, cva } from 'class-variance-authority'
import { Tabs as TabsPrimitive } from 'radix-ui'
import type * as React from 'react'

import { cn } from '@/lib/utils'

function Tabs({
  className,
  orientation = 'horizontal',
  ...props
}: React.ComponentProps<typeof TabsPrimitive.Root>) {
  return (
    <TabsPrimitive.Root
      data-slot="tabs"
      data-orientation={orientation}
      orientation={orientation}
      className={cn('group/tabs flex gap-2 data-[orientation=horizontal]:flex-col', className)}
      {...props}
    />
  )
}

// MES §States.Tabs — line variant is the canonical look (lime active text +
// underline + glow text-shadow). The legacy shadcn `pill` variant remains
// available as opt-in (admin/edge surfaces).
const tabsListVariants = cva(
  'group/tabs-list inline-flex w-fit items-center text-muted-foreground group-data-[orientation=vertical]/tabs:h-fit group-data-[orientation=vertical]/tabs:flex-col',
  {
    variants: {
      variant: {
        default:
          'gap-1 border-b border-border bg-transparent group-data-[orientation=horizontal]/tabs:h-9',
        pill: 'gap-0 rounded-lg bg-muted p-[3px] group-data-[orientation=horizontal]/tabs:h-9',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  },
)

function TabsList({
  className,
  variant = 'default',
  ...props
}: React.ComponentProps<typeof TabsPrimitive.List> & VariantProps<typeof tabsListVariants>) {
  return (
    <TabsPrimitive.List
      data-slot="tabs-list"
      data-variant={variant}
      className={cn(tabsListVariants({ variant }), className)}
      {...props}
    />
  )
}

function TabsTrigger({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      data-slot="tabs-trigger"
      className={cn(
        // Common: layout, sizing, transitions.
        'relative inline-flex items-center gap-2 whitespace-nowrap text-sm font-medium transition-colors outline-none disabled:pointer-events-none disabled:opacity-50',
        "[&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
        // Default (line) variant — MES style.
        'group-data-[variant=default]/tabs-list:px-3.5 group-data-[variant=default]/tabs-list:py-2 group-data-[variant=default]/tabs-list:text-muted-foreground hover:group-data-[variant=default]/tabs-list:text-foreground',
        // Active state (line): lime text + glow text-shadow + bottom underline via ::after.
        'group-data-[variant=default]/tabs-list:data-[state=active]:font-semibold group-data-[variant=default]/tabs-list:data-[state=active]:text-accent',
        'group-data-[variant=default]/tabs-list:data-[state=active]:[text-shadow:0_0_8px_rgba(174,234,0,0.35)]',
        "group-data-[variant=default]/tabs-list:data-[state=active]:after:content-[''] group-data-[variant=default]/tabs-list:data-[state=active]:after:absolute group-data-[variant=default]/tabs-list:data-[state=active]:after:inset-x-0 group-data-[variant=default]/tabs-list:data-[state=active]:after:-bottom-px group-data-[variant=default]/tabs-list:data-[state=active]:after:h-0.5 group-data-[variant=default]/tabs-list:data-[state=active]:after:bg-accent group-data-[variant=default]/tabs-list:data-[state=active]:after:shadow-[0_0_8px_rgba(174,234,0,0.45)]",
        // Pill variant (legacy) — keep prior styling intact.
        'group-data-[variant=pill]/tabs-list:flex-1 group-data-[variant=pill]/tabs-list:rounded-md group-data-[variant=pill]/tabs-list:border group-data-[variant=pill]/tabs-list:border-transparent group-data-[variant=pill]/tabs-list:px-2 group-data-[variant=pill]/tabs-list:py-1 group-data-[variant=pill]/tabs-list:text-foreground/60 hover:group-data-[variant=pill]/tabs-list:text-foreground',
        'group-data-[variant=pill]/tabs-list:data-[state=active]:bg-background group-data-[variant=pill]/tabs-list:data-[state=active]:text-foreground group-data-[variant=pill]/tabs-list:data-[state=active]:shadow-sm',
        className,
      )}
      {...props}
    />
  )
}

function TabsContent({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.Content>) {
  return (
    <TabsPrimitive.Content
      data-slot="tabs-content"
      className={cn('flex-1 outline-none', className)}
      {...props}
    />
  )
}

export { Tabs, TabsList, TabsTrigger, TabsContent }
