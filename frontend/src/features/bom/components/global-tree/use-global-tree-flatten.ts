import type { GlobalNomenclatureTreeOut } from '@/lib/api/generated/types.ts/globalNomenclatureTreeOut'
import type { GlobalProjectSectionOut } from '@/lib/api/generated/types.ts/globalProjectSectionOut'
import type { StructureAssemblyOut } from '@/lib/api/generated/types.ts/structureAssemblyOut'
import type { StructureMaterialOut } from '@/lib/api/generated/types.ts/structureMaterialOut'
import type { StructurePartOut } from '@/lib/api/generated/types.ts/structurePartOut'
import { useMemo } from 'react'

export type GlobalTreeRowKind =
  | 'project-header'
  | 'global-header'
  | 'folder'
  | 'orphan-folder'
  | 'assembly'
  | 'part'
  | 'material'
  | 'component'
  | 'cyclic'

export interface GlobalTreeRow {
  /** Unique compound key (used as React key + for `expanded` set). */
  key: string
  kind: GlobalTreeRowKind
  depth: number
  /** Project context for project-scoped rows; null for global folders/materials. */
  projectId: number | null
  /** The id of the entity referenced by this row (group / asm / part / material / project). */
  entityId: number
  /** Optional component edge id when the row represents an AssemblyComponent. */
  componentId: number | null
  /** Parent assembly id when the row sits inside a BOM expansion. */
  parentAssemblyId: number | null
  code: string
  name: string
  /** For Part rows: the linked material's label (passed up so the row can show "← MAT"). */
  materialLabel: string | null
  quantity: number | null
  hasChildren: boolean
  isExpanded: boolean
  isActive: boolean
  /**
   * For folder rows: the NomenclatureGroup id (== entityId for kind='folder').
   * For items inside a folder: undefined.
   */
  folderGroupId?: number
}

interface FlattenOpts {
  expanded: ReadonlySet<string>
}

/**
 * Flattens the global aggregator response into a depth-tagged row stream.
 *
 * Top sections (in order):
 *   1. one section per project → project-header → folder tree → items inside
 *      folders → ungrouped items bucket → recursive BOM expansion under
 *      Assembly rows;
 *   2. global-materials section → folder tree → materials inside folders →
 *      ungrouped materials bucket.
 *
 * Folder tree is always rendered first inside a section; items hang off
 * folders by `group_id`. Assembly items expand into AssemblyComponents using
 * the embedded structure_tree.
 *
 * Pure function, called from `useGlobalTreeFlatten`. Tests cover the
 * deterministic ordering rules via the same export.
 */
export function flattenGlobalTree(
  data: GlobalNomenclatureTreeOut,
  opts: FlattenOpts,
): GlobalTreeRow[] {
  const out: GlobalTreeRow[] = []
  for (const project of data.projects) {
    pushProjectSection(project, opts, out)
  }
  pushGlobalMaterialsSection(data.global_materials, opts, out)
  return out
}

function pushProjectSection(
  project: GlobalProjectSectionOut,
  opts: FlattenOpts,
  out: GlobalTreeRow[],
): void {
  const headerKey = projectHeaderKey(project.id)
  const isProjectExpanded = opts.expanded.has(headerKey)
  out.push({
    key: headerKey,
    kind: 'project-header',
    depth: 0,
    projectId: project.id,
    entityId: project.id,
    componentId: null,
    parentAssemblyId: null,
    code: project.code,
    name: project.name,
    materialLabel: null,
    quantity: null,
    hasChildren: true,
    isExpanded: isProjectExpanded,
    isActive: project.is_active,
  })
  if (!isProjectExpanded) return

  const lookups = makeLookups(
    project.structure_tree.assemblies,
    project.structure_tree.parts,
    project.structure_tree.materials,
  )
  // 1С-style primary location: parts/assemblies appear in the catalog only when
  // they aren't already shown inside a parent assembly. Backend pre-computes
  // these flags in `structure_tree` (orphan_part_ids / top_level_assembly_ids);
  // `lookups` above stays unfiltered so BOM expansion still resolves children.
  const topLevelAsmIds = new Set(project.structure_tree.top_level_assembly_ids)
  const orphanPartIds = new Set(project.structure_tree.orphan_part_ids)
  const partsByGroup = bucketByGroup(
    project.structure_tree.parts.filter((p) => orphanPartIds.has(p.id)),
    (p) => p.group_id ?? null,
  )
  const assemblyByGroup = bucketByGroup(
    project.structure_tree.assemblies.filter((a) => topLevelAsmIds.has(a.id)),
    (a) => a.group_id ?? null,
  )

  // Folder tree: build parent_id graph from project.groups.
  const folderChildren = bucketByGroup(project.groups, (g) => g.parent_id ?? null)
  pushFoldersRecursive({
    projectId: project.id,
    parentGroupId: null,
    depth: 1,
    folderChildren,
    assemblyByGroup,
    partsByGroup,
    lookups,
    opts,
    out,
  })

  // Ungrouped items: parts/assemblies with group_id=null appear directly
  // under the project header (mixed with real folders) at depth 1. No
  // virtual "(Без папки)" bucket — top-level positioning *is* the signal.
  const ungroupedAsms = (assemblyByGroup.get(null) ?? []) as StructureAssemblyOut[]
  const ungroupedParts = (partsByGroup.get(null) ?? []) as StructurePartOut[]
  const projectHeaderRowKey = projectHeaderKey(project.id)
  for (const asm of ungroupedAsms) {
    pushAssemblyAt({
      asm,
      depth: 1,
      parentKey: projectHeaderRowKey,
      projectId: project.id,
      ancestors: new Set([asm.id]),
      lookups,
      opts,
      out,
    })
  }
  for (const part of ungroupedParts) {
    pushPartAt({
      part,
      depth: 1,
      parentKey: projectHeaderRowKey,
      projectId: project.id,
      materialsById: lookups.materialsById,
      opts,
      out,
    })
  }
}

function pushGlobalMaterialsSection(
  section: GlobalNomenclatureTreeOut['global_materials'],
  opts: FlattenOpts,
  out: GlobalTreeRow[],
): void {
  const headerKey = globalHeaderKey()
  const isExpanded = opts.expanded.has(headerKey)
  out.push({
    key: headerKey,
    kind: 'global-header',
    depth: 0,
    projectId: null,
    entityId: 0,
    componentId: null,
    parentAssemblyId: null,
    code: 'GLOBAL',
    name: 'Глобальний каталог матеріалів',
    materialLabel: null,
    quantity: null,
    hasChildren: true,
    isExpanded,
    isActive: true,
  })
  if (!isExpanded) return

  const folderChildren = bucketByGroup(section.groups, (g) => g.parent_id ?? null)
  const materialsByGroup = bucketByGroup(section.materials, (m) => m.group_id ?? null)

  pushGlobalFoldersRecursive({
    parentGroupId: null,
    depth: 1,
    folderChildren,
    materialsByGroup,
    opts,
    out,
  })

  // Ungrouped global materials — depth 1 directly under global-header.
  const ungrouped = materialsByGroup.get(null) ?? []
  for (const mat of ungrouped) {
    out.push({
      key: `${headerKey}>mat:${mat.id}`,
      kind: 'material',
      depth: 1,
      projectId: null,
      entityId: mat.id,
      componentId: null,
      parentAssemblyId: null,
      code: mat.code,
      name: mat.name,
      materialLabel: null,
      quantity: null,
      hasChildren: false,
      isExpanded: false,
      isActive: mat.is_active,
    })
  }
}

interface FolderRecArgs {
  projectId: number
  parentGroupId: number | null
  depth: number
  folderChildren: Map<
    number | null,
    Array<{ id: number; code: string; name: string; is_active: boolean }>
  >
  assemblyByGroup: Map<number | null, StructureAssemblyOut[]>
  partsByGroup: Map<number | null, StructurePartOut[]>
  lookups: Lookups
  opts: FlattenOpts
  out: GlobalTreeRow[]
}

function pushFoldersRecursive(args: FolderRecArgs): void {
  const folders = args.folderChildren.get(args.parentGroupId) ?? []
  for (const folder of folders) {
    const folderKey = folderRowKey(args.projectId, folder.id)
    const expanded = args.opts.expanded.has(folderKey)
    const childFolders = args.folderChildren.get(folder.id) ?? []
    const childAsms = args.assemblyByGroup.get(folder.id) ?? []
    const childParts = args.partsByGroup.get(folder.id) ?? []
    args.out.push({
      key: folderKey,
      kind: 'folder',
      depth: args.depth,
      projectId: args.projectId,
      entityId: folder.id,
      componentId: null,
      parentAssemblyId: null,
      code: folder.code,
      name: folder.name,
      materialLabel: null,
      quantity: null,
      hasChildren: childFolders.length + childAsms.length + childParts.length > 0,
      isExpanded: expanded,
      isActive: folder.is_active,
      folderGroupId: folder.id,
    })
    if (!expanded) continue
    pushFoldersRecursive({ ...args, parentGroupId: folder.id, depth: args.depth + 1 })
    for (const asm of childAsms) {
      pushAssemblyAt({
        asm,
        depth: args.depth + 1,
        parentKey: folderKey,
        projectId: args.projectId,
        ancestors: new Set([asm.id]),
        lookups: args.lookups,
        opts: args.opts,
        out: args.out,
      })
    }
    for (const part of childParts) {
      pushPartAt({
        part,
        depth: args.depth + 1,
        parentKey: folderKey,
        projectId: args.projectId,
        materialsById: args.lookups.materialsById,
        opts: args.opts,
        out: args.out,
      })
    }
  }
}

interface GlobalFolderRecArgs {
  parentGroupId: number | null
  depth: number
  folderChildren: Map<
    number | null,
    Array<{ id: number; code: string; name: string; is_active: boolean }>
  >
  materialsByGroup: Map<number | null, GlobalNomenclatureTreeOut['global_materials']['materials']>
  opts: FlattenOpts
  out: GlobalTreeRow[]
}

function pushGlobalFoldersRecursive(args: GlobalFolderRecArgs): void {
  const folders = args.folderChildren.get(args.parentGroupId) ?? []
  for (const folder of folders) {
    const folderKey = folderRowKey('glb', folder.id)
    const expanded = args.opts.expanded.has(folderKey)
    const childFolders = args.folderChildren.get(folder.id) ?? []
    const childMats = args.materialsByGroup.get(folder.id) ?? []
    args.out.push({
      key: folderKey,
      kind: 'folder',
      depth: args.depth,
      projectId: null,
      entityId: folder.id,
      componentId: null,
      parentAssemblyId: null,
      code: folder.code,
      name: folder.name,
      materialLabel: null,
      quantity: null,
      hasChildren: childFolders.length + childMats.length > 0,
      isExpanded: expanded,
      isActive: folder.is_active,
      folderGroupId: folder.id,
    })
    if (!expanded) continue
    pushGlobalFoldersRecursive({ ...args, parentGroupId: folder.id, depth: args.depth + 1 })
    for (const mat of childMats) {
      args.out.push({
        key: `${folderKey}>mat:${mat.id}`,
        kind: 'material',
        depth: args.depth + 1,
        projectId: null,
        entityId: mat.id,
        componentId: null,
        parentAssemblyId: null,
        code: mat.code,
        name: mat.name,
        materialLabel: null,
        quantity: null,
        hasChildren: false,
        isExpanded: false,
        isActive: mat.is_active,
      })
    }
  }
}

interface AssemblyAtArgs {
  asm: StructureAssemblyOut
  depth: number
  parentKey: string
  projectId: number
  ancestors: ReadonlySet<number>
  lookups: Lookups
  opts: FlattenOpts
  out: GlobalTreeRow[]
}

function pushAssemblyAt(a: AssemblyAtArgs): void {
  const asmKey = `${a.parentKey}>asm:${a.asm.id}`
  const expanded = a.opts.expanded.has(asmKey)
  a.out.push({
    key: asmKey,
    kind: 'assembly',
    depth: a.depth,
    projectId: a.projectId,
    entityId: a.asm.id,
    componentId: null,
    parentAssemblyId: null,
    code: a.asm.code,
    name: a.asm.name,
    materialLabel: null,
    quantity: a.asm.quantity_planned,
    hasChildren: a.asm.components.length > 0,
    isExpanded: expanded,
    isActive: a.asm.is_active,
  })
  if (!expanded) return
  for (const cmp of a.asm.components) {
    if (cmp.component_kind === 'DET') {
      const part = a.lookups.partsById.get(cmp.component_id)
      if (!part) continue
      const cmpKey = `${asmKey}>cmp:${cmp.id}>part`
      const material =
        part.material_id != null ? (a.lookups.materialsById.get(part.material_id) ?? null) : null
      const matLabel = material?.code ?? null
      const cmpExpanded = a.opts.expanded.has(cmpKey)
      a.out.push({
        key: cmpKey,
        kind: 'component',
        depth: a.depth + 1,
        projectId: a.projectId,
        entityId: part.id,
        componentId: cmp.id,
        parentAssemblyId: a.asm.id,
        code: part.code,
        name: part.name,
        materialLabel: matLabel,
        quantity: cmp.quantity,
        hasChildren: material !== null,
        isExpanded: cmpExpanded,
        isActive: part.is_active,
      })
      if (cmpExpanded && material) {
        a.out.push({
          key: `${cmpKey}>mat:${material.id}`,
          kind: 'material',
          depth: a.depth + 2,
          projectId: null,
          entityId: material.id,
          componentId: null,
          parentAssemblyId: null,
          code: material.code,
          name: material.name,
          materialLabel: null,
          quantity: null,
          hasChildren: false,
          isExpanded: false,
          isActive: material.is_active,
        })
      }
    } else {
      const sub = a.lookups.assembliesById.get(cmp.component_id)
      const cmpKey = `${asmKey}>cmp:${cmp.id}>asm`
      if (a.ancestors.has(cmp.component_id)) {
        a.out.push({
          key: cmpKey,
          kind: 'cyclic',
          depth: a.depth + 1,
          projectId: a.projectId,
          entityId: cmp.component_id,
          componentId: cmp.id,
          parentAssemblyId: a.asm.id,
          code: sub?.code ?? `#${cmp.component_id}`,
          name: sub?.name ?? '',
          materialLabel: null,
          quantity: cmp.quantity,
          hasChildren: false,
          isExpanded: false,
          isActive: true,
        })
        continue
      }
      if (!sub) continue
      const next = new Set(a.ancestors)
      next.add(sub.id)
      // Reuse pushAssemblyAt to recurse into the sub-Asm. Component rows
      // produced via this branch use a deterministic key prefix so they can
      // also be selected (kind=assembly).
      pushAssemblyAt({ ...a, asm: sub, depth: a.depth + 1, parentKey: cmpKey, ancestors: next })
    }
  }
}

interface PartAtArgs {
  part: StructurePartOut
  depth: number
  parentKey: string
  projectId: number
  materialsById: Map<number, StructureMaterialOut>
  opts: FlattenOpts
  out: GlobalTreeRow[]
}

function pushPartAt(a: PartAtArgs): void {
  const partKey = `${a.parentKey}>part:${a.part.id}`
  const matLabel =
    a.part.material_id != null ? (a.materialsById.get(a.part.material_id)?.code ?? null) : null
  const expanded = a.opts.expanded.has(partKey)
  a.out.push({
    key: partKey,
    kind: 'part',
    depth: a.depth,
    projectId: a.projectId,
    entityId: a.part.id,
    componentId: null,
    parentAssemblyId: null,
    code: a.part.code,
    name: a.part.name,
    materialLabel: matLabel,
    quantity: null,
    hasChildren: a.part.material_id != null,
    isExpanded: expanded,
    isActive: a.part.is_active,
  })
  if (expanded && a.part.material_id != null) {
    const mat = a.materialsById.get(a.part.material_id)
    if (mat) {
      a.out.push({
        key: `${partKey}>mat:${mat.id}`,
        kind: 'material',
        depth: a.depth + 1,
        projectId: null,
        entityId: mat.id,
        componentId: null,
        parentAssemblyId: null,
        code: mat.code,
        name: mat.name,
        materialLabel: null,
        quantity: null,
        hasChildren: false,
        isExpanded: false,
        isActive: mat.is_active,
      })
    }
  }
}

interface Lookups {
  assembliesById: Map<number, StructureAssemblyOut>
  partsById: Map<number, StructurePartOut>
  materialsById: Map<number, StructureMaterialOut>
}

function makeLookups(
  asms: StructureAssemblyOut[],
  parts: StructurePartOut[],
  mats: StructureMaterialOut[],
): Lookups {
  return {
    assembliesById: new Map(asms.map((a) => [a.id, a])),
    partsById: new Map(parts.map((p) => [p.id, p])),
    materialsById: new Map(mats.map((m) => [m.id, m])),
  }
}

function bucketByGroup<T>(
  items: readonly T[],
  getGroup: (item: T) => number | null,
): Map<number | null, T[]> {
  const out = new Map<number | null, T[]>()
  for (const item of items) {
    const g = getGroup(item)
    const arr = out.get(g)
    if (arr) arr.push(item)
    else out.set(g, [item])
  }
  return out
}

const projectHeaderKey = (pid: number) => `proj:${pid}`
const globalHeaderKey = () => 'glb'
const folderRowKey = (scope: number | 'glb', gid: number) =>
  `${typeof scope === 'number' ? `proj:${scope}` : scope}>folder:${gid}`

export function useGlobalTreeFlatten(
  data: GlobalNomenclatureTreeOut,
  expanded: ReadonlySet<string>,
): readonly GlobalTreeRow[] {
  return useMemo(() => flattenGlobalTree(data, { expanded }), [data, expanded])
}
