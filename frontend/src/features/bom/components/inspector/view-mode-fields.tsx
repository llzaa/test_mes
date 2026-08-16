import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PartOut } from '@/lib/api/generated/types.ts/partOut'
import { messages } from '@/lib/i18n/messages'
import { useQuery, useSuspenseQuery } from '@tanstack/react-query'
import { format } from 'date-fns'
import { uk } from 'date-fns/locale'
import type { ReactNode } from 'react'

import { computeAssemblyComposition } from '../../hooks/use-tree-flatten'
import { projectMaterialsQuery } from '../../queries/bom-query'
import { nomenclatureTreeQuery } from '../../queries/nomenclature-tree-query'
import { unitsQuery } from '../../queries/pickers-queries'
import {
  assemblyUsedInQuery,
  materialUsedInQuery,
  partUsedInQuery,
} from '../../queries/used-in-query'
import { DrawingPreviewCard } from './drawing-preview'

interface FieldRow {
  label: string
  value: ReactNode
}

const SECTIONS = messages.bom.inspector.sections
const FOOTER = messages.bom.inspector.footer

/** True when a value is meaningful enough to display.
 *  Empty strings and `null`/`undefined` are hidden so the panel doesn't
 *  fill with rows of `—`. `0` and `false` are kept (they are real signals).
 */
function hasValue(v: ReactNode): boolean {
  if (v === null || v === undefined) return false
  if (typeof v === 'string' && v.trim() === '') return false
  return true
}

/** Read-only field list. Rows with empty values are skipped — there is no
 *  point in showing "Креслення —" 60 times in a row. */
function FieldList({ rows }: { rows: FieldRow[] }) {
  const visible = rows.filter((r) => hasValue(r.value))
  if (visible.length === 0) return null
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1.5 text-sm">
      {visible.map((r) => (
        <div key={r.label} className="contents">
          <dt className="text-muted-foreground">{r.label}</dt>
          <dd className="truncate">{r.value}</dd>
        </div>
      ))}
    </dl>
  )
}

function Section({ title, rows }: { title: string; rows: FieldRow[] }) {
  if (rows.filter((r) => hasValue(r.value)).length === 0) return null
  return (
    <section className="space-y-1.5">
      <h3 className="text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {title}
      </h3>
      <FieldList rows={rows} />
    </section>
  )
}

/** NomenclatureGroup breadcrumb above the hero. Shows the path of group
 *  names (`Б / Б2 / Б2 балка`) when the entity is filed under a group.
 *  Hidden entirely when `groupPath` is empty so unfiled entities stay
 *  visually quiet. */
function GroupBreadcrumb({ groupPath }: { groupPath: readonly string[] }) {
  if (groupPath.length === 0) return null
  return (
    <nav
      aria-label="Шлях у каталозі"
      className="flex flex-wrap items-center gap-x-1 text-2xs text-muted-foreground"
    >
      {groupPath.map((segment, idx) => (
        <span key={`${idx}-${segment}`} className="flex items-center gap-x-1">
          {idx > 0 && <span aria-hidden>·</span>}
          <span>{segment}</span>
        </span>
      ))}
    </nav>
  )
}

/** Hero header — large name + monospace code with subtle prefix, plus a
 *  status pill when the entity is archived. Replaces the previous
 *  "Identity" dl section so the entity has a real visual handle. */
function IdentityHero({ code, name }: { code: string; name: string }) {
  // Common code patterns are `MAT-007`, `PRT-12`, `ASM-3`. The 3-letter
  // prefix carries no information for the user (it duplicates the section
  // they're already viewing), so de-emphasise it by tone but keep it for
  // copy-paste compatibility.
  const dashIdx = code.indexOf('-')
  const prefix = dashIdx >= 0 ? code.slice(0, dashIdx + 1) : ''
  const suffix = dashIdx >= 0 ? code.slice(dashIdx + 1) : code
  return (
    <header className="space-y-1">
      <div className="font-mono text-xs tracking-tight">
        {prefix && <span className="text-muted-foreground">{prefix}</span>}
        <span className="text-foreground">{suffix}</span>
      </div>
      <h2 className="break-words text-base font-semibold leading-tight text-foreground">{name}</h2>
    </header>
  )
}

/** Multi-line notes block. Unlike the dl rows the value is allowed to wrap
 *  and span multiple lines. Hidden when notes are empty. */
function NotesBlock({ notes }: { notes: string }) {
  if (!hasValue(notes)) return null
  return (
    <section className="space-y-1.5">
      <h3 className="text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {SECTIONS.notes}
      </h3>
      <p className="whitespace-pre-wrap text-sm text-foreground">{notes}</p>
    </section>
  )
}

/** Created/updated timestamps. Backend stores UTC; display in local zone
 *  with `uk` locale per AGENTS.md numerical/time precision rules. */
function TimestampsFooter({
  createdAt,
  updatedAt,
}: {
  createdAt: string
  updatedAt: string
}) {
  const fmt = (iso: string) => format(new Date(iso), 'dd.MM.yyyy HH:mm', { locale: uk })
  // Suppress "updated" when it's identical to "created" — happens for
  // freshly-created entities that the user hasn't edited yet.
  const updatedDiffers = createdAt !== updatedAt
  return (
    <footer className="border-t border-border pt-3 font-mono text-2xs tabular-nums text-muted-foreground">
      <div className="flex flex-wrap gap-x-3 gap-y-0.5">
        <span>
          {FOOTER.created}: {fmt(createdAt)}
        </span>
        {updatedDiffers && (
          <span>
            {FOOTER.updated}: {fmt(updatedAt)}
          </span>
        )}
      </div>
    </footer>
  )
}

/** Resolves `default_unit_id → "шт"` style label using the cached units
 *  list. Returns `null` while the cache is empty (e.g., a freshly-loaded
 *  page without any picker mounted yet) or the id is missing — the
 *  consumer renders nothing when value is null. */
function useUnitLabel(unitId: number | null | undefined): string | null {
  const { data: units } = useQuery(unitsQuery())
  if (!unitId || !units) return null
  const found = units.find((u) => u.id === unitId)
  if (!found) return null
  return found.short_name || found.code
}

/** Resolves `material_id → "MAT-007 Двотавр IPE240"`. Same fall-through
 *  behaviour as `useUnitLabel`. ProjectId is unused at runtime (catalog
 *  is global) but threaded for query-key parity. */
function useMaterialLabel(materialId: number | null | undefined, projectId: number): string | null {
  const { data: materials } = useQuery(projectMaterialsQuery(projectId))
  if (!materialId || !materials) return null
  const found = materials.find((m) => m.id === materialId)
  if (!found) return null
  return `${found.code} · ${found.name}`
}

/** Wraps the drawing preview card with the inspector's standard section
 *  chrome (uppercase title + spacing). Hidden entirely when the entity
 *  has no drawing attached — keeps the panel quiet for parts that aren't
 *  expected to carry one. */
function DrawingSection({ sheetId }: { sheetId: number | null | undefined }) {
  if (!sheetId) return null
  return (
    <section className="space-y-1.5">
      <h3 className="text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {SECTIONS.drawing}
      </h3>
      <DrawingPreviewCard sheetId={sheetId} />
    </section>
  )
}

export function MaterialView({ m, projectId }: { m: MaterialOut; projectId: number }) {
  const unitLabel = useUnitLabel(m.default_unit_id)
  return (
    <div className="space-y-4">
      <GroupBreadcrumb groupPath={m.group_path} />
      <IdentityHero code={m.code} name={m.name} />
      <Section
        title={SECTIONS.properties}
        rows={[
          {
            label: 'Одиниця',
            value: unitLabel ?? (m.default_unit_id ? `#${m.default_unit_id}` : null),
          },
        ]}
      />
      <MaterialUsedInSection projectId={projectId} materialId={m.id} />
      <NotesBlock notes={m.notes} />
      <TimestampsFooter createdAt={m.created_at} updatedAt={m.updated_at} />
    </div>
  )
}

export function PartView({ p, projectId }: { p: PartOut; projectId: number }) {
  const unitLabel = useUnitLabel(p.default_unit_id)
  const materialLabel = useMaterialLabel(p.material_id, projectId)
  return (
    <div className="space-y-4">
      <GroupBreadcrumb groupPath={p.group_path} />
      <IdentityHero code={p.code} name={p.name} />
      <Section
        title={SECTIONS.material}
        rows={[
          { label: 'Матеріал', value: materialLabel ?? `#${p.material_id}` },
          {
            label: 'Одиниця',
            value: unitLabel ?? (p.default_unit_id ? `#${p.default_unit_id}` : null),
          },
        ]}
      />
      <Section
        title={SECTIONS.properties}
        rows={[
          { label: 'Довжина', value: p.length_mm ? `${p.length_mm} мм` : null },
          { label: 'Вага одиниці', value: p.unit_weight_kg ? `${p.unit_weight_kg} кг` : null },
        ]}
      />
      <PartUsedInSection projectId={projectId} partId={p.id} />
      <DrawingSection sheetId={p.drawing_sheet_id} />
      <NotesBlock notes={p.notes} />
      <TimestampsFooter createdAt={p.created_at} updatedAt={p.updated_at} />
    </div>
  )
}

export function AssemblyView({ a, projectId }: { a: AssemblyOut; projectId: number }) {
  const unitLabel = useUnitLabel(a.default_unit_id)
  return (
    <div className="space-y-4">
      <GroupBreadcrumb groupPath={a.group_path} />
      <IdentityHero code={a.code} name={a.name} />
      <Section
        title={SECTIONS.quantity}
        rows={[
          { label: 'Кількість план.', value: a.quantity_planned },
          { label: 'Вага одиниці', value: a.unit_weight_kg ? `${a.unit_weight_kg} кг` : null },
          {
            label: 'Одиниця',
            value: unitLabel ?? (a.default_unit_id ? `#${a.default_unit_id}` : null),
          },
        ]}
      />
      <CompositionSection projectId={projectId} assemblyId={a.id} />
      <AssemblyUsedInSection projectId={projectId} assemblyId={a.id} />
      <DrawingSection sheetId={a.drawing_sheet_id} />
      <NotesBlock notes={a.notes} />
      <TimestampsFooter createdAt={a.created_at} updatedAt={a.updated_at} />
    </div>
  )
}

/** Inline composition stats: direct children split, total leaf parts, unique
 *  materials. Reads the tree from the cache (already populated by the page's
 *  loader), so no extra round-trip. Hidden when the assembly is empty. */
function CompositionSection({ projectId, assemblyId }: { projectId: number; assemblyId: number }) {
  const { data: tree } = useSuspenseQuery(nomenclatureTreeQuery(projectId))
  const comp = computeAssemblyComposition(tree, assemblyId)
  if (!comp || comp.direct === 0) return null
  const C = messages.bom.inspector.composition
  return (
    <Section
      title={C.title}
      rows={[
        {
          label: C.direct,
          value: C.directSplit(comp.direct, comp.directAssemblies, comp.directParts),
        },
        { label: C.totalLeafParts, value: comp.totalLeafParts },
        { label: C.uniqueMaterials, value: comp.uniqueMaterialIds },
      ]}
    />
  )
}

/** Lists the parent assemblies that use a given Part as a component. Hidden
 *  when the part isn't wired into any assembly. */
function PartUsedInSection({ projectId, partId }: { projectId: number; partId: number }) {
  const { data } = useQuery(partUsedInQuery(projectId, partId))
  return <UsedInAssemblyList rows={data ?? []} />
}

/** Same as `PartUsedInSection` but for sub-Assemblies — lists parents that
 *  include this assembly as a sub-component. */
function AssemblyUsedInSection({
  projectId,
  assemblyId,
}: {
  projectId: number
  assemblyId: number
}) {
  const { data } = useQuery(assemblyUsedInQuery(projectId, assemblyId))
  return <UsedInAssemblyList rows={data ?? []} />
}

/** Renders a list of parent assemblies; empty list → nothing. Each row shows
 *  the parent code/name + the per-parent quantity. */
function UsedInAssemblyList({
  rows,
}: {
  rows: ReadonlyArray<{ assembly_id: number; code: string; name: string; quantity: number }>
}) {
  if (rows.length === 0) return null
  const U = messages.bom.inspector.usedIn
  return (
    <section className="space-y-1.5">
      <h3 className="text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {U.title}
      </h3>
      <ul className="space-y-0.5 text-sm">
        {rows.map((r) => (
          <li
            key={r.assembly_id}
            className="flex items-baseline justify-between gap-2 text-foreground"
          >
            <span className="truncate">
              <span className="font-mono text-xs text-muted-foreground">{r.code}</span>
              {r.name && r.name !== r.code && <span> · {r.name}</span>}
            </span>
            <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
              {U.partInAssembly(r.quantity)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Material-side counterpart: which Parts use this Material in the project. */
function MaterialUsedInSection({
  projectId,
  materialId,
}: {
  projectId: number
  materialId: number
}) {
  const { data } = useQuery(materialUsedInQuery(projectId, materialId))
  const rows = data ?? []
  if (rows.length === 0) return null
  const U = messages.bom.inspector.usedIn
  return (
    <section className="space-y-1.5">
      <h3 className="text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {U.title} <span className="text-muted-foreground">· {U.materialInPart(rows.length)}</span>
      </h3>
      <ul className="space-y-0.5 text-sm">
        {rows.map((r) => (
          <li key={r.part_id} className="truncate text-foreground">
            <span className="font-mono text-xs text-muted-foreground">{r.code}</span>
            {r.name && r.name !== r.code && <span> · {r.name}</span>}
          </li>
        ))}
      </ul>
    </section>
  )
}
