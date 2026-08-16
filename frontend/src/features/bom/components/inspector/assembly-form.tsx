import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import type { AssemblyCreate } from '@/lib/api/generated/types.ts/assemblyCreate'
import type { AssemblyOut } from '@/lib/api/generated/types.ts/assemblyOut'
import type { AssemblyUpdate } from '@/lib/api/generated/types.ts/assemblyUpdate'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import * as z from 'zod'

import { useCreateAssemblyGlobal, useUpdateAssemblyGlobal } from '../../queries/global-mutations'
import { useCreateAssembly, useUpdateAssembly } from '../../queries/nomenclature-mutations'
import { AssemblyPicker } from '../pickers/assembly-picker'
import { DrawingSheetPicker } from '../pickers/drawing-sheet-picker'
import { NomenclatureGroupPicker } from '../pickers/nomenclature-group-picker'
import { ProjectPicker } from '../pickers/project-picker'
import { UnitPicker } from '../pickers/unit-picker'
import { applyApiErrors } from './apply-api-errors'
import { FormField } from './form-field'

const m = messages.bom.forms

const optionalDecimalString = z.string().superRefine((value, ctx) => {
  if (value === '') return
  const n = Number(value)
  if (!Number.isFinite(n) || n < 0) {
    ctx.addIssue({ code: 'custom', message: m.common.nonNegative })
  }
})

const positiveIntFromString = z.string().superRefine((value, ctx) => {
  const n = Number(value)
  if (value === '' || !Number.isInteger(n) || n < 1) {
    ctx.addIssue({ code: 'custom', message: m.common.positive })
  }
})

export const AssemblySchema = z.object({
  code: z.string().max(64),
  name: z.string().trim().min(1, m.common.required),
  quantity_planned: positiveIntFromString,
  unit_weight_kg: optionalDecimalString,
  drawing_sheet_id: z.number().int().positive().nullable(),
  default_unit_id: z.number().int().positive().nullable(),
  group_id: z.number().int().positive().nullable(),
  // Optional in both schema and submit — empty value creates a top-level
  // Asm; positive int creates a sub-Asm under the chosen parent. Edit-mode
  // never sends this field on the wire.
  parent_assembly_id: z.number().int().positive().nullable(),
  // Only used in `requireProjectPicker` mode — submit handler enforces presence.
  project_id: z.number().int().positive().nullable(),
  notes: z.string().max(500),
  is_active: z.boolean(),
})

export type AssemblyFormValues = z.infer<typeof AssemblySchema>

export const ASSEMBLY_FORM_FIELDS: ReadonlySet<string> = new Set([
  'code',
  'name',
  'quantity_planned',
  'unit_weight_kg',
  'drawing_sheet_id',
  'default_unit_id',
  'group_id',
  'parent_assembly_id',
  'project_id',
  'notes',
  'is_active',
])

interface AssemblyFormProps {
  projectId: number
  mode: 'edit' | 'create'
  initialValues?: AssemblyOut
  onSuccess: () => void
  onCancel: () => void
  /**
   * When set, renders a ProjectPicker as the first field in create-mode.
   * Used by the global Nomenclature page; the parent-Asm picker is hidden
   * because cross-project parent linkage isn't allowed and the user wires
   * the new Asm into a parent via DnD if needed.
   */
  requireProjectPicker?: boolean
  initialGroupId?: number | null
}

export function AssemblyForm({
  projectId,
  mode,
  initialValues,
  onSuccess,
  onCancel,
  requireProjectPicker = false,
  initialGroupId = null,
}: AssemblyFormProps) {
  const {
    control,
    register,
    handleSubmit,
    setError,
    watch,
    formState: { errors, isDirty },
  } = useForm<AssemblyFormValues>({
    resolver: zodResolver(AssemblySchema),
    defaultValues: {
      code: initialValues?.code ?? '',
      name: initialValues?.name ?? '',
      // Default planned-quantity is `1` for create; backend default is also
      // `1`, but echoing it in the input makes the field's purpose obvious.
      quantity_planned: String(initialValues?.quantity_planned ?? 1),
      unit_weight_kg: initialValues?.unit_weight_kg ?? '',
      drawing_sheet_id: initialValues?.drawing_sheet_id ?? null,
      default_unit_id: initialValues?.default_unit_id ?? null,
      group_id: initialValues?.group_id ?? initialGroupId ?? null,
      // Picker is rendered only in create-mode; null = top-level Asm.
      // Re-parenting after creation is via DnD (Phase 17c).
      parent_assembly_id: null,
      project_id: requireProjectPicker ? (projectId > 0 ? projectId : null) : projectId,
      notes: initialValues?.notes ?? '',
      is_active: initialValues?.is_active ?? true,
    },
  })

  const watchedProjectId = watch('project_id')
  const createMut = useCreateAssembly(projectId)
  const updateMut = useUpdateAssembly(projectId, initialValues?.id ?? 0)
  const createGlobalMut = useCreateAssemblyGlobal()
  const updateGlobalMut = useUpdateAssemblyGlobal()
  const mutation = requireProjectPicker
    ? mode === 'create'
      ? createGlobalMut
      : updateGlobalMut
    : mode === 'create'
      ? createMut
      : updateMut

  const applyApiError = (err: unknown) => {
    const result = applyApiErrors(err, ASSEMBLY_FORM_FIELDS, setError, m.common.saveError)
    if (result.banner) toast.error(result.banner)
  }

  const onSubmit = handleSubmit((values) => {
    const trimmedCode = (values.code ?? '').trim()
    const trimmedName = values.name.trim()
    const trimmedNotes = values.notes ?? ''
    const quantityPlanned = Number(values.quantity_planned)
    const unitWeightKg = values.unit_weight_kg === '' ? null : values.unit_weight_kg

    if (mode === 'create') {
      if (requireProjectPicker && (values.project_id === null || values.project_id <= 0)) {
        setError('project_id', { message: m.common.required })
        return
      }
      const payload: AssemblyCreate = {
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        quantity_planned: quantityPlanned,
        unit_weight_kg: unitWeightKg,
        drawing_sheet_id: values.drawing_sheet_id,
        default_unit_id: values.default_unit_id,
        group_id: values.group_id,
        // Optional parent — backend treats `undefined` and `null` identically
        // (top-level). Only forward when a parent is selected.
        ...(values.parent_assembly_id !== null
          ? { parent_assembly_id: values.parent_assembly_id }
          : {}),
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
      const payload: AssemblyUpdate = {
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        quantity_planned: quantityPlanned,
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
          { projectId, assemblyId: initialValues?.id ?? 0, payload },
          { onSuccess: onSuccessCb, onError: applyApiError },
        )
      } else {
        updateMut.mutate(payload, { onSuccess: onSuccessCb, onError: applyApiError })
      }
    }
  })

  const effectiveProjectId =
    requireProjectPicker && (watchedProjectId ?? 0) > 0 ? (watchedProjectId as number) : projectId

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate>
      {mode === 'create' && requireProjectPicker ? (
        <FormField label="Проєкт" htmlFor="asm-project" required error={errors.project_id?.message}>
          <Controller
            control={control}
            name="project_id"
            render={({ field }) => (
              <ProjectPicker
                id="asm-project"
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
          htmlFor="asm-parent"
          error={errors.parent_assembly_id?.message}
        >
          <Controller
            control={control}
            name="parent_assembly_id"
            render={({ field }) => (
              <AssemblyPicker
                id="asm-parent"
                name={field.name}
                projectId={projectId}
                value={field.value}
                onChange={field.onChange}
                placeholder="Верхній рівень"
              />
            )}
          />
        </FormField>
      ) : null}

      <FormField label={m.fields.code} htmlFor="assembly-code" error={errors.code?.message}>
        <Input
          id="assembly-code"
          autoComplete="off"
          placeholder={mode === 'create' ? m.common.codeAuto : undefined}
          {...register('code')}
        />
        {mode === 'edit' && (
          <p className="mt-1 text-xs text-muted-foreground">{m.common.codeRenameImpact}</p>
        )}
      </FormField>

      <FormField
        label={m.fields.name}
        htmlFor="assembly-name"
        required
        error={errors.name?.message}
      >
        <Input id="assembly-name" autoComplete="off" aria-required {...register('name')} />
      </FormField>

      <FormField
        label={m.fields.quantityPlanned}
        htmlFor="assembly-quantity"
        required
        error={errors.quantity_planned?.message}
      >
        <Input
          id="assembly-quantity"
          type="number"
          inputMode="numeric"
          min={1}
          step={1}
          aria-required
          {...register('quantity_planned')}
        />
      </FormField>

      <FormField
        label={m.fields.unitWeightKg}
        htmlFor="assembly-weight"
        error={errors.unit_weight_kg?.message}
      >
        <Input
          id="assembly-weight"
          type="text"
          inputMode="decimal"
          autoComplete="off"
          {...register('unit_weight_kg')}
        />
      </FormField>

      <FormField
        label={m.fields.drawingSheet}
        htmlFor="assembly-drawing"
        error={errors.drawing_sheet_id?.message}
      >
        <Controller
          control={control}
          name="drawing_sheet_id"
          render={({ field }) => (
            <DrawingSheetPicker
              id="assembly-drawing"
              name={field.name}
              projectId={projectId}
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      </FormField>

      <FormField
        label={m.fields.unit}
        htmlFor="assembly-unit"
        error={errors.default_unit_id?.message}
      >
        <Controller
          control={control}
          name="default_unit_id"
          render={({ field }) => (
            <UnitPicker
              id="assembly-unit"
              name={field.name}
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      </FormField>

      <FormField label="Папка" htmlFor="assembly-group" error={errors.group_id?.message}>
        <Controller
          control={control}
          name="group_id"
          render={({ field }) => (
            <NomenclatureGroupPicker
              id="assembly-group"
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

      <FormField label={m.fields.notes} htmlFor="assembly-notes" error={errors.notes?.message}>
        <textarea
          id="assembly-notes"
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
              id="assembly-is-active"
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
