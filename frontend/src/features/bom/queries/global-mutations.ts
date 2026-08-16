import {
  appsBomApiCreateAssemblyEndpoint,
  appsBomApiCreateComponentEndpoint,
  appsBomApiCreateGroupEndpoint,
  appsBomApiCreatePartEndpoint,
  appsBomApiDeleteAssemblyEndpoint,
  appsBomApiDeleteGroupEndpoint,
  appsBomApiDeletePartEndpoint,
  appsBomApiUpdateAssemblyEndpoint,
  appsBomApiUpdateGroupEndpoint,
  appsBomApiUpdatePartEndpoint,
  appsCatalogApiDeleteMaterial,
  appsCatalogApiUpdateMaterial,
  getAppsBomApiGetAssemblyQueryKey,
  getAppsBomApiGetGroupQueryKey,
  getAppsBomApiGetPartQueryKey,
  getAppsCatalogApiGetMaterialQueryKey,
} from '@/lib/api/generated/endpoints'
import type { AssemblyComponentCreate } from '@/lib/api/generated/types.ts/assemblyComponentCreate'
import type { AssemblyCreate } from '@/lib/api/generated/types.ts/assemblyCreate'
import type { AssemblyUpdate } from '@/lib/api/generated/types.ts/assemblyUpdate'
import type { MaterialUpdate } from '@/lib/api/generated/types.ts/materialUpdate'
import type { NomenclatureGroupCreate } from '@/lib/api/generated/types.ts/nomenclatureGroupCreate'
import type { NomenclatureGroupUpdate } from '@/lib/api/generated/types.ts/nomenclatureGroupUpdate'
import type { PartCreate } from '@/lib/api/generated/types.ts/partCreate'
import type { PartUpdate } from '@/lib/api/generated/types.ts/partUpdate'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { invalidateGlobalNomenclatureTree } from './global-nomenclature-tree-query'
import { invalidateNomenclatureTree } from './invalidate-nomenclature-tree'

/**
 * Mutation hooks for the global Nomenclature page.
 *
 * Difference from `nomenclature-mutations.ts`: project id is supplied as part
 * of the mutation variables (NOT the hook's curry argument). The global page
 * doesn't know which project a mutation will land on until the user picks one
 * (e.g. ProjectPicker in the create form, or DnD onto a row from a different
 * project section). React-Query hooks can't have their captured project id
 * change across renders, so we bind it via `mutateAsync({ projectId, ... })`.
 *
 * Cache invalidation: each hook invalidates BOTH the per-project structure
 * tree AND the global aggregator so either page surface stays fresh.
 *
 * Group CRUD lives here too — it's only relevant on the global page (the
 * per-project page intentionally doesn't expose folder management).
 */

// ---------------------------------------------------------- Part / Assembly

export function useCreatePartGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ projectId, payload }: { projectId: number; payload: PartCreate }) =>
      appsBomApiCreatePartEndpoint(projectId, payload),
    onSuccess: (_data, { projectId }) => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdatePartGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      projectId,
      partId,
      payload,
    }: {
      projectId: number
      partId: number
      payload: PartUpdate
    }) => appsBomApiUpdatePartEndpoint(projectId, partId, payload),
    onSuccess: (_data, { projectId, partId }) => {
      invalidateNomenclatureTree(qc, projectId)
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetPartQueryKey(projectId, partId) })
    },
  })
}

export function useCreateAssemblyGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      projectId,
      payload,
    }: {
      projectId: number
      payload: AssemblyCreate
    }) => appsBomApiCreateAssemblyEndpoint(projectId, payload),
    onSuccess: (_data, { projectId }) => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdateAssemblyGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      projectId,
      assemblyId,
      payload,
    }: {
      projectId: number
      assemblyId: number
      payload: AssemblyUpdate
    }) => appsBomApiUpdateAssemblyEndpoint(projectId, assemblyId, payload),
    onSuccess: (_data, { projectId, assemblyId }) => {
      invalidateNomenclatureTree(qc, projectId)
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetAssemblyQueryKey(projectId, assemblyId) })
    },
  })
}

// --------------------------------------------------- AssemblyComponent (BOM)

export function useCreateComponentGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      projectId,
      assemblyId,
      payload,
    }: {
      projectId: number
      assemblyId: number
      payload: AssemblyComponentCreate
    }) => appsBomApiCreateComponentEndpoint(projectId, assemblyId, payload),
    onSuccess: (_data, { projectId }) => invalidateNomenclatureTree(qc, projectId),
  })
}

// ------------------------------------------------------------------ Material

export function useUpdateMaterialGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ materialId, payload }: { materialId: number; payload: MaterialUpdate }) =>
      appsCatalogApiUpdateMaterial(materialId, payload),
    onSuccess: (_data, { materialId }) => {
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsCatalogApiGetMaterialQueryKey(materialId) })
    },
  })
}

// ----------------------------------------------------- NomenclatureGroup CRUD

export function useCreateGroupGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: NomenclatureGroupCreate) => appsBomApiCreateGroupEndpoint(payload),
    onSuccess: (_data, payload) => {
      invalidateGlobalNomenclatureTree(qc)
      // Also nudge the per-project structure tree if the new group is project-scoped.
      if (payload.project_id != null) invalidateNomenclatureTree(qc, payload.project_id)
    },
  })
}

export function useUpdateGroupGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ groupId, payload }: { groupId: number; payload: NomenclatureGroupUpdate }) =>
      appsBomApiUpdateGroupEndpoint(groupId, payload),
    onSuccess: (_data, { groupId }) => {
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetGroupQueryKey(groupId) })
    },
  })
}

export function useDeleteGroupGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (groupId: number) => appsBomApiDeleteGroupEndpoint(groupId),
    onSuccess: () => invalidateGlobalNomenclatureTree(qc),
  })
}

// ---------------------------------------------------- Hard delete (entity rows)

export function useDeleteMaterialGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ materialId }: { materialId: number }) =>
      appsCatalogApiDeleteMaterial(materialId),
    onSuccess: (_data, { materialId }) => {
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsCatalogApiGetMaterialQueryKey(materialId) })
    },
  })
}

export function useDeletePartGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ projectId, partId }: { projectId: number; partId: number }) =>
      appsBomApiDeletePartEndpoint(projectId, partId),
    onSuccess: (_data, { projectId, partId }) => {
      invalidateNomenclatureTree(qc, projectId)
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetPartQueryKey(projectId, partId) })
    },
  })
}

export function useDeleteAssemblyGlobal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ projectId, assemblyId }: { projectId: number; assemblyId: number }) =>
      appsBomApiDeleteAssemblyEndpoint(projectId, assemblyId),
    onSuccess: (_data, { projectId, assemblyId }) => {
      invalidateNomenclatureTree(qc, projectId)
      invalidateGlobalNomenclatureTree(qc)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetAssemblyQueryKey(projectId, assemblyId) })
    },
  })
}
