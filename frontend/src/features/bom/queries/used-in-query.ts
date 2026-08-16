import {
  appsBomApiListAssembliesUsingAssembly,
  appsBomApiListAssembliesUsingPart,
  appsBomApiListPartsUsingMaterial,
  getAppsBomApiListAssembliesUsingAssemblyQueryKey,
  getAppsBomApiListAssembliesUsingPartQueryKey,
  getAppsBomApiListPartsUsingMaterialQueryKey,
} from '@/lib/api/generated/endpoints'
import type { UsedInAssemblyOut } from '@/lib/api/generated/types.ts/usedInAssemblyOut'
import type { UsedInPartOut } from '@/lib/api/generated/types.ts/usedInPartOut'
import { queryOptions } from '@tanstack/react-query'

/**
 * Lists parent assemblies that consume the given Part as a component.
 * Drives the inspector «Використовується у» section for Parts.
 */
export const partUsedInQuery = (projectId: number, partId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListAssembliesUsingPartQueryKey(projectId, partId),
    queryFn: async ({ signal }) =>
      (await appsBomApiListAssembliesUsingPart(projectId, partId, {
        signal,
      })) as unknown as UsedInAssemblyOut[],
    staleTime: 30_000,
    enabled: Number.isFinite(projectId) && projectId > 0 && Number.isFinite(partId) && partId > 0,
  })

/** Same shape as `partUsedInQuery` but for sub-Assemblies. */
export const assemblyUsedInQuery = (projectId: number, assemblyId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListAssembliesUsingAssemblyQueryKey(projectId, assemblyId),
    queryFn: async ({ signal }) =>
      (await appsBomApiListAssembliesUsingAssembly(projectId, assemblyId, {
        signal,
      })) as unknown as UsedInAssemblyOut[],
    staleTime: 30_000,
    enabled:
      Number.isFinite(projectId) && projectId > 0 && Number.isFinite(assemblyId) && assemblyId > 0,
  })

/** Lists Parts (project-scoped) that have this Material as their default. */
export const materialUsedInQuery = (projectId: number, materialId: number) =>
  queryOptions({
    queryKey: getAppsBomApiListPartsUsingMaterialQueryKey(projectId, materialId),
    queryFn: async ({ signal }) =>
      (await appsBomApiListPartsUsingMaterial(projectId, materialId, {
        signal,
      })) as unknown as UsedInPartOut[],
    staleTime: 30_000,
    enabled:
      Number.isFinite(projectId) && projectId > 0 && Number.isFinite(materialId) && materialId > 0,
  })
