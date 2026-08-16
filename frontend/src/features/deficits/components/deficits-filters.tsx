import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import { formatMaterial } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Check, Filter, Search, X } from 'lucide-react'
import { useState } from 'react'
import type { PartOption } from '../lib/filter-tree'

export type DeficitsFilterMode = 'all' | 'with-deficit'
export type DeficitsViewMode = 'tree' | 'assemblies' | 'materials' | 'parts'

interface DeficitsFiltersProps {
  viewMode: DeficitsViewMode
  onViewModeChange: (view: DeficitsViewMode) => void
  mode: DeficitsFilterMode
  onModeChange: (mode: DeficitsFilterMode) => void
  availableMaterialCodes: readonly string[]
  selectedMaterialCodes: ReadonlySet<string>
  onMaterialsChange: (next: ReadonlySet<string>) => void
  materialByCode: ReadonlyMap<string, MaterialOut>
  availableParts: readonly PartOption[]
  selectedPartIds: ReadonlySet<number>
  onPartsChange: (next: ReadonlySet<number>) => void
  query: string
  onQueryChange: (next: string) => void
}

export function DeficitsFilters({
  viewMode,
  onViewModeChange,
  mode,
  onModeChange,
  availableMaterialCodes,
  selectedMaterialCodes,
  onMaterialsChange,
  materialByCode,
  availableParts,
  selectedPartIds,
  onPartsChange,
  query,
  onQueryChange,
}: DeficitsFiltersProps) {
  const [matOpen, setMatOpen] = useState(false)
  const [matSearch, setMatSearch] = useState('')
  const [partOpen, setPartOpen] = useState(false)
  const [partSearch, setPartSearch] = useState('')

  const isDefault =
    mode === 'all' &&
    selectedMaterialCodes.size === 0 &&
    selectedPartIds.size === 0 &&
    query.length === 0

  const toggleMaterial = (code: string) => {
    const next = new Set(selectedMaterialCodes)
    if (next.has(code)) next.delete(code)
    else next.add(code)
    onMaterialsChange(next)
  }

  const togglePart = (id: number) => {
    const next = new Set(selectedPartIds)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    onPartsChange(next)
  }

  const clearMaterials = () => onMaterialsChange(new Set())
  const clearParts = () => onPartsChange(new Set())
  const reset = () => {
    onModeChange('all')
    clearMaterials()
    clearParts()
    onQueryChange('')
  }

  const matchesMaterialSearch = (code: string) => {
    if (!matSearch) return true
    const q = matSearch.toLowerCase()
    const m = materialByCode.get(code)
    const label = m ? formatMaterial(m).toLowerCase() : code.toLowerCase()
    return label.includes(q) || code.toLowerCase().includes(q)
  }
  const visibleMaterials = availableMaterialCodes.filter(matchesMaterialSearch)

  const matchesPartSearch = (p: PartOption) => {
    if (!partSearch) return true
    const q = partSearch.toLowerCase()
    return p.code.toLowerCase().includes(q) || p.name.toLowerCase().includes(q)
  }
  const visibleParts = availableParts.filter(matchesPartSearch)

  const materialTriggerLabel =
    selectedMaterialCodes.size === 0
      ? messages.deficits.filters.materialPlaceholder
      : selectedMaterialCodes.size === 1
        ? (() => {
            const [code] = selectedMaterialCodes
            const m = code ? materialByCode.get(code) : undefined
            return m ? formatMaterial(m) : (code ?? '')
          })()
        : `${messages.deficits.filters.material}: ${selectedMaterialCodes.size}`

  const partTriggerLabel =
    selectedPartIds.size === 0
      ? messages.deficits.filters.partPlaceholder
      : selectedPartIds.size === 1
        ? (() => {
            const [id] = selectedPartIds
            const p = id != null ? availableParts.find((x) => x.id === id) : undefined
            return p ? `${p.code} · ${p.name}` : `#${id}`
          })()
        : `${messages.deficits.filters.part}: ${selectedPartIds.size}`

  return (
    <div className="mb-3 flex flex-wrap items-center gap-3">
      <Tabs
        value={viewMode}
        onValueChange={(v) => onViewModeChange(v as DeficitsViewMode)}
        aria-label={messages.deficits.filters.view}
      >
        <TabsList variant="pill">
          <TabsTrigger value="tree">{messages.deficits.filters.viewStructure}</TabsTrigger>
          <TabsTrigger value="assemblies">{messages.deficits.filters.viewAssembly}</TabsTrigger>
          <TabsTrigger value="parts">{messages.deficits.filters.viewPart}</TabsTrigger>
          <TabsTrigger value="materials">{messages.deficits.filters.viewMaterial}</TabsTrigger>
        </TabsList>
      </Tabs>

      <div className="h-6 w-px bg-border" aria-hidden />

      <Tabs value={mode} onValueChange={(v) => onModeChange(v as DeficitsFilterMode)}>
        <TabsList variant="pill">
          <TabsTrigger value="all">{messages.deficits.filters.all}</TabsTrigger>
          <TabsTrigger value="with-deficit">{messages.deficits.filters.withDeficit}</TabsTrigger>
        </TabsList>
      </Tabs>

      <div className="relative">
        <Search
          size={14}
          className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          type="search"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          placeholder={messages.deficits.filters.searchPlaceholder}
          aria-label={messages.deficits.filters.search}
          className="h-9 w-[240px] pl-8"
        />
      </div>

      {viewMode === 'materials' && (
        <Popover open={matOpen} onOpenChange={setMatOpen}>
          <PopoverTrigger asChild>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={messages.deficits.filters.material}
              disabled={availableMaterialCodes.length === 0}
              className={cn(selectedMaterialCodes.size > 0 && 'border-primary text-primary')}
            >
              <Filter size={14} />
              <span className="truncate max-w-[220px]">{materialTriggerLabel}</span>
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-[320px] p-0" align="start" sideOffset={4}>
            <Command shouldFilter={false}>
              <CommandInput
                placeholder={`${messages.common.search}…`}
                value={matSearch}
                onValueChange={setMatSearch}
              />
              <CommandList>
                {visibleMaterials.length === 0 ? (
                  <CommandEmpty>{messages.common.noData}</CommandEmpty>
                ) : (
                  <CommandGroup>
                    {visibleMaterials.map((code) => {
                      const m = materialByCode.get(code)
                      const label = m ? formatMaterial(m) : code
                      const isSelected = selectedMaterialCodes.has(code)
                      return (
                        <CommandItem key={code} value={code} onSelect={() => toggleMaterial(code)}>
                          <Check
                            className={cn(
                              'size-4 shrink-0',
                              isSelected ? 'opacity-100' : 'opacity-0',
                            )}
                            aria-hidden
                          />
                          <span className="truncate">{label}</span>
                        </CommandItem>
                      )
                    })}
                  </CommandGroup>
                )}
              </CommandList>
            </Command>
            {selectedMaterialCodes.size > 0 && (
              <div className="flex justify-end border-t border-border p-2">
                <Button type="button" variant="ghost" size="sm" onClick={clearMaterials}>
                  <X size={12} /> {messages.deficits.filters.reset}
                </Button>
              </div>
            )}
          </PopoverContent>
        </Popover>
      )}

      {viewMode === 'parts' && (
        <Popover open={partOpen} onOpenChange={setPartOpen}>
          <PopoverTrigger asChild>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={messages.deficits.filters.part}
              disabled={availableParts.length === 0}
              className={cn(selectedPartIds.size > 0 && 'border-primary text-primary')}
            >
              <Filter size={14} />
              <span className="truncate max-w-[240px]">{partTriggerLabel}</span>
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-[360px] p-0" align="start" sideOffset={4}>
            <Command shouldFilter={false}>
              <CommandInput
                placeholder={`${messages.common.search}…`}
                value={partSearch}
                onValueChange={setPartSearch}
              />
              <CommandList>
                {visibleParts.length === 0 ? (
                  <CommandEmpty>{messages.common.noData}</CommandEmpty>
                ) : (
                  <CommandGroup>
                    {visibleParts.slice(0, 200).map((p) => {
                      const isSelected = selectedPartIds.has(p.id)
                      return (
                        <CommandItem
                          key={p.id}
                          value={`${p.code} ${p.name}`}
                          onSelect={() => togglePart(p.id)}
                        >
                          <Check
                            className={cn(
                              'size-4 shrink-0',
                              isSelected ? 'opacity-100' : 'opacity-0',
                            )}
                            aria-hidden
                          />
                          <span className="font-mono text-xs text-accent">{p.code}</span>
                          <span className="ml-2 truncate text-xs text-muted-foreground">
                            · {p.name}
                          </span>
                        </CommandItem>
                      )
                    })}
                  </CommandGroup>
                )}
              </CommandList>
            </Command>
            {selectedPartIds.size > 0 && (
              <div className="flex justify-end border-t border-border p-2">
                <Button type="button" variant="ghost" size="sm" onClick={clearParts}>
                  <X size={12} /> {messages.deficits.filters.reset}
                </Button>
              </div>
            )}
          </PopoverContent>
        </Popover>
      )}

      {viewMode === 'materials' && selectedMaterialCodes.size > 0 && (
        <div className="flex flex-wrap items-center gap-1">
          {[...selectedMaterialCodes].map((code) => {
            const m = materialByCode.get(code)
            const label = m ? formatMaterial(m) : code
            return (
              <Badge key={`mat-${code}`} variant="outline" className="gap-1 pr-1">
                <span className="truncate max-w-[160px]">{label}</span>
                <button
                  type="button"
                  aria-label={messages.deficits.filters.reset}
                  onClick={() => toggleMaterial(code)}
                  className="inline-flex size-4 items-center justify-center rounded-sm hover:bg-muted"
                >
                  <X size={10} />
                </button>
              </Badge>
            )
          })}
        </div>
      )}

      {viewMode === 'parts' && selectedPartIds.size > 0 && (
        <div className="flex flex-wrap items-center gap-1">
          {[...selectedPartIds].map((id) => {
            const p = availableParts.find((x) => x.id === id)
            return (
              <Badge key={`part-${id}`} variant="outline" className="gap-1 pr-1">
                <span className="truncate max-w-[180px] font-mono text-[11px]">
                  {p ? p.code : `#${id}`}
                </span>
                <button
                  type="button"
                  aria-label={messages.deficits.filters.reset}
                  onClick={() => togglePart(id)}
                  className="inline-flex size-4 items-center justify-center rounded-sm hover:bg-muted"
                >
                  <X size={10} />
                </button>
              </Badge>
            )
          })}
        </div>
      )}

      {!isDefault && (
        <Button type="button" variant="ghost" size="sm" onClick={reset} className="ml-auto">
          <X size={14} /> {messages.deficits.filters.reset}
        </Button>
      )}
    </div>
  )
}
