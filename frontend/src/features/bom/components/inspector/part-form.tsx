import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import type { PartCreate } from '@/lib/api/generated/types.ts/partCreate'
import type { PartOut } from '@/lib/api/generated/types.ts/partOut'
import type { PartUpdate } from '@/lib/api/generated/types.ts/partUpdate'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import * as z from 'zod'

import { useCreatePartGlobal, useUpdatePartGlobal } from '../../queries/global-mutations'
import { useCreatePart, useUpdatePart } from '../../queries/nomenclature-mutations'
import { AssemblyPicker } from '../pickers/assembly-picker'
import { DrawingSheetPicker } from '../pickers/drawing-sheet-picker'
import { MaterialPicker } from '../pickers/material-picker'
import { NomenclatureGroupPicker } from '../pickers/nomenclature-group-picker'
import { ProjectPicker } from '../pickers/project-picker'
import { UnitPicker } from '../pickers/unit-picker'
import { applyApiErrors } from './apply-api-errors'
import { FormField } from './form-field'

const m = messages.bom.forms

/** Empty string in the form input → `null` on the wire. Anything else is
 *  passed through as a string (backend `Decimal` accepts both number and
 *  string; staying with the string preserves precision and avoids the
 *  float-forbidden rule). Pure validation: ensure it parses as a finite
 *  non-negative number when present. */
const optionalDecimalString = z.string().superRefine((value, ctx) => {
  if (value === '') return
  const n = Number(value)
  if (!Number.isFinite(n) || n < 0) {
    ctx.addIssue({ code: 'custom', message: m.common.nonNegative })
  }
})

const optionalIntFromString = z.string().superRefine((value, ctx) => {
  if (value === '') return
  const n = Number(value)
  if (!Number.isInteger(n) || n < 0) {
    ctx.addIssue({ code: 'custom', message: m.common.nonNegative })
  }
})

export const PartSchema = z.object({
  code: z.string().max(64),
  name: z.string().trim().min(1, m.common.required),
  material_id: z.number({ message: m.common.required }).int().positive(),
  length_mm: optionalIntFromString,
  unit_weight_kg: optionalDecimalString,
  drawing_sheet_id: z.number().int().positive().nullable(),
  default_unit_id: z.number().int().positive().nullable(),
  group_id: z.number().int().positive().nullable(),
  // Schema-level allows `null` so the field can be initialized empty;
  // create-mode submit handler enforces non-null (a Part must have a
  // parent Asm) UNLESS `requireProjectPicker` mode (1С-style global page
  // creates orphan parts that are later wired into Asms via DnD).
  parent_assembly_id: z.number().int().positive().nullable(),
  // Only used in `requireProjectPicker` mode — submit handler enforces presence.
  project_id: z.number().int().positive().nullable(),
  notes: z.string().max(500),
  is_active: z.boolean(),
})

export type PartFormValues = z.infer<typeof PartSchema>

export const PART_FORM_FIELDS: ReadonlySet<string> = new Set([
  'code',
  'name',
  'material_id',
  'length_mm',
  'unit_weight_kg',
  'drawing_sheet_id',
  'default_unit_id',
  'group_id',
  'parent_assembly_id',
  'project_id',
  'notes',
  'is_active',
])

interface PartFormProps {
  /**
   * Project context. Per-project page passes the route param. Global page
   * passes either the URL-preselected project id or `0` when no preselect
   * exists — in the latter case `requireProjectPicker` MUST be enabled so
   * the user picks one.
   */
  projectId: number
  mode: 'edit' | 'create'
  initialValues?: PartOut
  onSuccess: () => void
  onCancel: () => void
  /**
   * When set, renders a ProjectPicker as the first field in create-mode and
   * a NomenclatureGroup picker for folder placement; `parent_assembly_id` is
   * not required (creates an orphan part). Used by the global Nomenclature
   * page where a Part may be created cross-project and wired to an Asm later.
   */
  requireProjectPicker?: boolean
  /** Initial NomenclatureGroup id when invoked from a folder context. */
  initialGroupId?: number | null
}

export function PartForm({
  projectId,
  mode,
  initialValues,
  onSuccess,
  onCancel,
  requireProjectPicker = false,
  initialGroupId = null,
}: PartFormProps) {
  const {
    control,
    register,
    handleSubmit,
    setError,
    watch,
    formState: { errors, isDirty },
  } = useForm<PartFormValues>({
    resolver: zodResolver(PartSchema),
    defaultValues: {
      code: initialValues?.code ?? '',
      name: initialValues?.name ?? '',
      // material_id is "unset" until the user picks. We use `0` here as a
      // sentinel that the Zod schema rejects (must be > 0), so a forgotten
      // pick surfaces as the standard `required` error rather than a crash
      // on `null` when zodResolver hits `int().positive()`.
      material_id: initialValues?.material_id ?? (0 as unknown as number),
      length_mm: initialValues?.length_mm != null ? String(initialValues.length_mm) : '',
      unit_weight_kg: initialValues?.unit_weight_kg ?? '',
      drawing_sheet_id: initialValues?.drawing_sheet_id ?? null,
      default_unit_id: initialValues?.default_unit_id ?? null,
      group_id: initialValues?.group_id ?? initialGroupId ?? null,
      // Only used in create-mode (the picker is not rendered in edit-mode);
      // parent re-assignment after creation is handled via DnD on the
      // existing AsmComponent edge (Phase 17c).
      parent_assembly_id: null,
      // Pre-fill from URL `?project=N` if known; otherwise the picker stays
      // unpicked and the submit guard surfaces a required error.
      project_id: requireProjectPicker ? (projectId > 0 ? projectId : null) : projectId,
      notes: initialValues?.notes ?? '',
      is_active: initialValues?.is_active ?? true,
    },
  })

  const watchedProjectId = watch('project_id')
  // Per-project mutation hooks (capture projectId at construction time).
  const createMut = useCreatePart(projectId)
  const updateMut = useUpdatePart(projectId, initialValues?.id ?? 0)
  // Global-mode hooks (project supplied per-call).
  const createGlobalMut = useCreatePartGlobal()
  const updateGlobalMut = useUpdatePartGlobal()
  const mutation = requireProjectPicker
    ? mode === 'create'
      ? createGlobalMut
      : updateGlobalMut
    : mode === 'create'
      ? createMut
      : updateMut

  const applyApiError = (err: unknown) => {
    const result = applyApiErrors(err, PART_FORM_FIELDS, setError, m.common.saveError)
    if (result.banner) toast.error(result.banner)
  }

  const onSubmit = handleSubmit((values) => {
    const trimmedCode = (values.code ?? '').trim()
    const trimmedName = values.name.trim()
    const trimmedNotes = values.notes ?? ''
    const lengthMm = values.length_mm === '' ? null : Number(values.length_mm)
    // unit_weight_kg stays as string on the wire — backend `Decimal` parses
    // strings with no precision loss. Empty string → null.
    const unitWeightKg = values.unit_weight_kg === '' ? null : values.unit_weight_kg

    if (mode === 'create') {
      // Per-project page: parent Asm is required (atomic create-with-parent).
      // Global page: project picker required, parent optional (orphan-OK; the
      // user can wire the part into an Asm later via DnD).
      if (requireProjectPicker) {
        if (values.project_id === null || values.project_id <= 0) {
          setError('project_id', { message: m.common.required })
          return
        }
      } else if (values.parent_assembly_id === null) {
        setError('parent_assembly_id', { message: m.common.parentAssemblyRequired })
        return
      }
      const payload: PartCreate = {
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        material_id: values.material_id,
        length_mm: lengthMm,
        unit_weight_kg: unitWeightKg,
        drawing_sheet_id: values.drawing_sheet_id,
        default_unit_id: values.default_unit_id,
        group_id: values.group_id,
        parent_assembly_id: values.parent_assembly_id,
        notes: trimmedNotes,
      }
      const onSuccessCb = () => {
        toast.success(m.common.created)
        onSuccess()
      }
      if (requireProjectPicker) {
        createGlobalMut.mutate(
          { projectId: values.project_id as number, payload },
          { onSuccess: onSuccessCb, onError: applyApiError },
        )
      } else {
        createMut.mutate(payload, { onSuccess: onSuccessCb, onError: applyApiError })
      }
    } else {
      const payload: PartUpdate = {
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        material_id: values.material_id,
        length_mm: lengthMm,
        unit_weight_kg: unitWeightKg,
        drawing_sheet_id: values.drawing_sheet_id,
        default_unit_id: values.default_unit_id,
        group_id: values.group_id,
        notes: trimmedNotes,
        is_active: values.is_active,
      }
      const onSuccessCb = () => {
        toast.success(m.common.saved)
        onSuccess()
      }
      if (requireProjectPicker) {
        updateGlobalMut.mutate(
          {
            projectId: projectId,
            partId: initialValues?.id ?? 0,
            payload,
          },
          { onSuccess: onSuccessCb, onError: applyApiError },
        )
      } else {
        updateMut.mutate(payload, { onSuccess: onSuccessCb, onError: applyApiError })
      }
    }
  })

  // In `requireProjectPicker` mode the parent-Asm + folder pickers must
  // narrow to the project the user just chose. Treat 0 / null as "no project
  // yet"; both pickers stay disabled until a project lands.
  const effectiveProjectId =
    requireProjectPicker && (watchedProjectId ?? 0) > 0 ? (watchedProjectId as number) : projectId

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate>
      {mode === 'create' && requireProjectPicker ? (
        <FormField
          label="Проєкт"
          htmlFor="part-project"
          required
          error={errors.project_id?.message}
        >
          <Controller
            control={control}
            name="project_id"
            render={({ field }) => (
              <ProjectPicker
                id="part-project"
                name={field.name}
                value={field.value}
                onChange={field.onChange}
              />
            )}
          />
        </FormField>
      ) : null}

      {mode === 'create' && !requireProjectPicker ? (
        <FormField
          label={m.fields.parentAssembly}
          htmlFor="part-parent"
          required
          error={errors.parent_assembly_id?.message}
        >
          <Controller
            control={control}
            name="parent_assembly_id"
            render={({ field }) => (
              <AssemblyPicker
                id="part-parent"
                name={field.name}
                projectId={projectId}
                value={field.value}
                onChange={field.onChange}
              />
            )}
          />
        </FormField>
      ) : null}

      <FormField label={m.fields.code} htmlFor="part-code" error={errors.code?.message}>
        <Input
          id="part-code"
          autoComplete="off"
          placeholder={mode === 'create' ? m.common.codeAuto : undefined}
          {...register('code')}
        />
        {mode === 'edit' && (
          <p className="mt-1 text-xs text-muted-foreground">{m.common.codeRenameImpact}</p>
        )}
      </FormField>

      <FormField label={m.fields.name} htmlFor="part-name" required error={errors.name?.message}>
        <Input id="part-name" autoComplete="off" aria-required {...register('name')} />
      </FormField>

      <FormField
        label={m.fields.material}
        htmlFor="part-material"
        required
        error={errors.material_id?.message}
      >
        <Controller
          control={control}
          name="material_id"
          render={({ field }) => (
            <MaterialPicker
              id="part-material"
              name={field.name}
              // The `0` sentinel resolves to "no selection" inside the
              // picker (no item has id 0), so the placeholder shows.
              value={field.value > 0 ? field.value : null}
              onChange={(id) => field.onChange(id ?? (0 as unknown as number))}
            />
          )}
        />
      </FormField>

      <FormField label={m.fields.lengthMm} htmlFor="part-length" error={errors.length_mm?.message}>
        <Input
          id="part-length"
          type="number"
          inputMode="numeric"
          min={0}
          step={1}
          {...register('length_mm')}
        />
      </FormField>

      <FormField
        label={m.fields.unitWeightKg}
        htmlFor="part-weight"
        error={errors.unit_weight_kg?.message}
      >
        <Input
          id="part-weight"
          type="text"
          inputMode="decimal"
          // No native `step` — keep the field as text so the user can
          // type `1.5` regardless of locale and we can pass the literal
          // string straight to the backend `Decimal`.
          autoComplete="off"
          {...register('unit_weight_kg')}
        />
      </FormField>

      <FormField
        label={m.fields.drawingSheet}
        htmlFor="part-drawing"
        error={errors.drawing_sheet_id?.message}
      >
        <Controller
          control={control}
          name="drawing_sheet_id"
          render={({ field }) => (
            <DrawingSheetPicker
              id="part-drawing"
              name={field.name}
              projectId={projectId}
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      </FormField>

      <FormField label={m.fields.unit} htmlFor="part-unit" error={errors.default_unit_id?.message}>
        <Controller
          control={control}
          name="default_unit_id"
          render={({ field }) => (
            <UnitPicker
              id="part-unit"
              name={field.name}
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      </FormField>

      <FormField label="Папка" htmlFor="part-group" error={errors.group_id?.message}>
        <Controller
          control={control}
          name="group_id"
          render={({ field }) => (
            <NomenclatureGroupPicker
              id="part-group"
              name={field.name}
              projectId={effectiveProjectId > 0 ? effectiveProjectId : undefined}
              disabled={effectiveProjectId <= 0}
              value={field.value}
              onChange={field.onChange}
              placeholder={effectiveProjectId <= 0 ? 'Спочатку виберіть проєкт' : 'Без папки'}
            />
          )}
        />
      </FormField>

      <FormField label={m.fields.notes} htmlFor="part-notes" error={errors.notes?.message}>
        <textarea
          id="part-notes"
          rows={3}
          className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
          {...register('notes')}
        />
      </FormField>

      {mode === 'edit' ? (
        <Controller
          control={control}
          name="is_active"
          render={({ field }) => (
            <IsActiveSwitchField
              id="part-is-active"
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      ) : null}

      <div className="flex justify-end gap-2 border-t border-border pt-4">
        <Button type="button" variant="outline" onClick={onCancel} disabled={mutation.isPending}>
          {messages.common.cancel}
        </Button>
        <Button type="submit" disabled={mutation.isPending || (mode === 'edit' && !isDirty)}>
          {mutation.isPending ? (
            <>
              <Loader2 className="mr-1 size-4 animate-spin" />
              {m.common.savePending}
            </>
          ) : (
            m.common.save
          )}
        </Button>
      </div>
    </form>
  )
}
