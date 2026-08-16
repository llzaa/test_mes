import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { messages } from '@/lib/i18n/messages'
import { Box, Folder, Layers, Package, Plus } from 'lucide-react'

import type { NodeKind } from '../../types'

export interface GlobalAddMenuProps {
  onAdd: (kind: NodeKind) => void
  /** Optional: open the folder-create dialog. If omitted, the menu hides
   *  the "+ Папка" option (e.g. when the user isn't an admin). */
  onAddFolder?: () => void
}

const ITEMS: ReadonlyArray<{
  kind: NodeKind
  label: string
  description: string
  icon: typeof Plus
}> = [
  {
    kind: 'assembly',
    label: messages.bom.addMenu.items.assembly.label,
    description: messages.bom.addMenu.items.assembly.description,
    icon: Layers,
  },
  {
    kind: 'part',
    label: messages.bom.addMenu.items.part.label,
    description: messages.bom.addMenu.items.part.description,
    icon: Box,
  },
  {
    kind: 'material',
    label: messages.bom.addMenu.items.material.label,
    description: messages.bom.addMenu.items.material.description,
    icon: Package,
  },
]

/**
 * Type-first "+ Додати" dropdown for the global Nomenclature page. Mirrors
 * `AddMenu` but routes through a callback so the page can wire URL search
 * params (project / group preselect) instead of using the per-project
 * `useSelectedNode` hook.
 */
export function GlobalAddMenu({ onAdd, onAddFolder }: GlobalAddMenuProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button size="sm" variant="default" className="gap-1">
          <Plus />
          {messages.bom.addMenu.trigger}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        {ITEMS.map((item) => {
          const Icon = item.icon
          return (
            <DropdownMenuItem
              key={item.kind}
              onSelect={() => onAdd(item.kind)}
              className="cursor-pointer"
            >
              <Icon className="text-muted-foreground" />
              <div className="flex flex-col">
                <span className="text-sm">{item.label}</span>
                <span className="text-xs text-muted-foreground">{item.description}</span>
              </div>
            </DropdownMenuItem>
          )
        })}
        {onAddFolder ? (
          <DropdownMenuItem onSelect={onAddFolder} className="cursor-pointer">
            <Folder className="text-muted-foreground" />
            <div className="flex flex-col">
              <span className="text-sm">Папка</span>
              <span className="text-xs text-muted-foreground">Глобальна або проєктна</span>
            </div>
          </DropdownMenuItem>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
