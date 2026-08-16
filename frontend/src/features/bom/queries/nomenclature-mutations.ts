import { ApiError } from '@/lib/api/error'
import {
  appsBomApiCreateAssemblyEndpoint,
  appsBomApiCreateComponentEndpoint,
  appsBomApiCreatePartEndpoint,
  appsBomApiDeleteAssemblyEndpoint,
  appsBomApiDeleteComponentEndpoint,
  appsBomApiDeletePartEndpoint,
  appsBomApiUpdateAssemblyEndpoint,
  appsBomApiUpdateComponentEndpoint,
  appsBomApiUpdatePartEndpoint,
  appsCatalogApiCreateMaterial,
  appsCatalogApiDeleteMaterial,
  appsCatalogApiUpdateMaterial,
  getAppsBomApiGetAssemblyQueryKey,
  getAppsBomApiGetPartQueryKey,
  getAppsCatalogApiGetMaterialQueryKey,
} from '@/lib/api/generated/endpoints'
import type { AssemblyComponentCreate } from '@/lib/api/generated/types.ts/assemblyComponentCreate'
import type { AssemblyComponentUpdate } from '@/lib/api/generated/types.ts/assemblyComponentUpdate'
import type { AssemblyCreate } from '@/lib/api/generated/types.ts/assemblyCreate'
import type { AssemblyUpdate } from '@/lib/api/generated/types.ts/assemblyUpdate'
import type { MaterialCreate } from '@/lib/api/generated/types.ts/materialCreate'
import type { MaterialUpdate } from '@/lib/api/generated/types.ts/materialUpdate'
import type { PartCreate } from '@/lib/api/generated/types.ts/partCreate'
import type { PartUpdate } from '@/lib/api/generated/types.ts/partUpdate'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { invalidateNomenclatureTree } from './invalidate-nomenclature-tree'

/**
 * Mutations for the three nomenclature CRUD entities (Material, Part, Assembly).
 * Each hook returns the raw `useMutation(...)` result so call sites can attach
 * their own `onSuccess` / `onError` (RHF `setError` mapping, toast, sheet
 * close) on top of the built-in tree invalidation.
 *
 * Backend error envelope (per AGENTS.md "Error Response Codes"):
 *   400 / 409 → { errors: { field: [msg], non_field_errors?: [msg] } }
 *   409 cycle (Phase 3, BOM components) → additionally `cycle_path: [code, …]`
 *
 * All hooks invalidate the project's structure-tree query — both the default
 * (active-only) and `?include_inactive=true` cache entries — via the shared
 * `invalidateNomenclatureTree` helper.
 *
 * Material endpoints are global (no `projectId` in the URL); the `projectId`
 * parameter to those hooks is used only for cache invalidation.
 *
 * NomenclatureGroup CRUD is admin-only and not exposed via the frontend —
 * operators manage groups exclusively through Django Admin.
 */

// ---------------------------------------------------------------- Material

export function useCreateMaterial(projectId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: MaterialCreate) => appsCatalogApiCreateMaterial(payload),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdateMaterial(materialId: number, projectId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: MaterialUpdate) => appsCatalogApiUpdateMaterial(materialId, payload),
    onSuccess: () => {
      invalidateNomenclatureTree(qc, projectId)
      qc.invalidateQueries({ queryKey: getAppsCatalogApiGetMaterialQueryKey(materialId) })
    },
  })
}

export function useDeleteMaterial(materialId: number, projectId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsCatalogApiDeleteMaterial(materialId),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

// -------------------------------------------------------------------- Part

export function useCreatePart(projectId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: PartCreate) => appsBomApiCreatePartEndpoint(projectId, payload),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdatePart(projectId: number, partId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: PartUpdate) => appsBomApiUpdatePartEndpoint(projectId, partId, payload),
    onSuccess: () => {
      invalidateNomenclatureTree(qc, projectId)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetPartQueryKey(projectId, partId) })
    },
  })
}

export function useDeletePart(projectId: number, partId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsBomApiDeletePartEndpoint(projectId, partId),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

// ---------------------------------------------------------------- Assembly

export function useCreateAssembly(projectId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: AssemblyCreate) => appsBomApiCreateAssemblyEndpoint(projectId, payload),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdateAssembly(projectId: number, assemblyId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: AssemblyUpdate) =>
      appsBomApiUpdateAssemblyEndpoint(projectId, assemblyId, payload),
    onSuccess: () => {
      invalidateNomenclatureTree(qc, projectId)
      qc.invalidateQueries({ queryKey: getAppsBomApiGetAssemblyQueryKey(projectId, assemblyId) })
    },
  })
}

export function useDeleteAssembly(projectId: number, assemblyId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsBomApiDeleteAssemblyEndpoint(projectId, assemblyId),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

// ---------------------------------------------------------- AssemblyComponent

export function useCreateComponent(projectId: number, assemblyId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: AssemblyComponentCreate) =>
      appsBomApiCreateComponentEndpoint(projectId, assemblyId, payload),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useUpdateComponent(projectId: number, componentId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (payload: AssemblyComponentUpdate) =>
      appsBomApiUpdateComponentEndpoint(projectId, componentId, payload),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

export function useDeleteComponent(projectId: number, componentId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => appsBomApiDeleteComponentEndpoint(projectId, componentId),
    onSuccess: () => invalidateNomenclatureTree(qc, projectId),
  })
}

/**
 * Extract `cycle_path` from a 409 ApiError body.
 *
 * Backend wraps cycle violations in `extract_cycle_response`
 * (`apps/common/exception_handlers.py`), surfacing the path as a top-level
 * key alongside the standard `errors` envelope:
 *   {"errors": {"non_field_errors": ["Створює цикл: ..."]},
 *    "cycle_path": ["ASM-042", "ASM-007", "ASM-042"]}
 *
 * `parseApiError` preserves the raw body on `ApiError.body`; we read from
 * there so 409 responses with non-cycle errors (e.g. active_refs blocker)
 * cleanly fall through and callers handle them with the regular envelope.
 */
export function extractCyclePath(err: unknown): string[] | null {
  if (!(err instanceof ApiError)) return null
  if (err.status !== 409) return null
  const body = err.body as { cycle_path?: unknown } | null | undefined
  const path = body?.cycle_path
  if (!Array.isArray(path)) return null
  if (!path.every((s) => typeof s === 'string')) return null
  return path
}
