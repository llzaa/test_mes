import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import type { MaterialCreate } from '@/lib/api/generated/types.ts/materialCreate'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { MaterialUpdate } from '@/lib/api/generated/types.ts/materialUpdate'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import * as z from 'zod'

import { useCreateMaterial, useUpdateMaterial } from '../../queries/nomenclature-mutations'
import { NomenclatureGroupPicker } from '../pickers/nomenclature-group-picker'
import { UnitPicker } from '../pickers/unit-picker'
import { applyApiErrors } from './apply-api-errors'
import { FormField } from './form-field'

const m = messages.bom.forms

export const MaterialSchema = z.object({
  code: z.string().max(64),
  name: z.string().trim().min(1, m.common.required),
  default_unit_id: z.number().int().positive().nullable(),
  group_id: z.number().int().positive().nullable(),
  notes: z.string().max(500),
  is_active: z.boolean(),
})

export type MaterialFormValues = z.infer<typeof MaterialSchema>

export const MATERIAL_FORM_FIELDS: ReadonlySet<string> = new Set([
  'code',
  'name',
  'default_unit_id',
  'group_id',
  'notes',
  'is_active',
])

interface MaterialFormProps {
  /** Used only for tree-cache invalidation; Material catalog is global. */
  projectId: number
  mode: 'edit' | 'create'
  initialValues?: MaterialOut
  onSuccess: () => void
  onCancel: () => void
  /** Initial NomenclatureGroup id when invoked from a folder context. */
  initialGroupId?: number | null
}

/**
 * Material create/edit form. The same component handles both modes — the
 * difference is which mutation hook drives the submit and whether the
 * `is_active` checkbox renders (create-mode hides it; the backend defaults
 * `is_active=true` and we don't surface a way to create archived rows).
 *
 * Error mapping per `AGENTS.md` "Error Response Codes":
 *   400 / 409 with `errors.<field>: [msg]` → `form.setError(field, ...)`
 *   `errors.non_field_errors[0]` (and 409 banners) → toast
 *   Anything else → generic toast.
 */
export function MaterialForm({
  projectId,
  mode,
  initialValues,
  onSuccess,
  onCancel,
  initialGroupId = null,
}: MaterialFormProps) {
  const {
    control,
    register,
    handleSubmit,
    setError,
    formState: { errors, isDirty },
  } = useForm<MaterialFormValues>({
    resolver: zodResolver(MaterialSchema),
    defaultValues: {
      code: initialValues?.code ?? '',
      name: initialValues?.name ?? '',
      default_unit_id: initialValues?.default_unit_id ?? null,
      group_id: initialValues?.group_id ?? initialGroupId ?? null,
      notes: initialValues?.notes ?? '',
      is_active: initialValues?.is_active ?? true,
    },
  })

  // Both hooks are unconditionally called per Rules of Hooks; only the chosen
  // one fires its mutationFn on submit. `materialId ?? 0` for the unused
  // update hook is fine — it's never invoked in create-mode.
  const createMut = useCreateMaterial(projectId)
  const updateMut = useUpdateMaterial(initialValues?.id ?? 0, projectId)
  const mutation = mode === 'create' ? createMut : updateMut

  const applyApiError = (err: unknown) => {
    const result = applyApiErrors(err, MATERIAL_FORM_FIELDS, setError, m.common.saveError)
    if (result.banner) toast.error(result.banner)
  }

  const onSubmit = handleSubmit((values) => {
    const trimmedNotes = values.notes ?? ''
    const trimmedCode = (values.code ?? '').trim()
    const trimmedName = values.name.trim()

    if (mode === 'create') {
      const payload: MaterialCreate = {
        // Empty string sent only when the user typed something then erased
        // it — backend accepts an empty `code` (auto-generates). Keeping
        // the field present round-trips cleanly with `MaterialCreate.code?`.
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        default_unit_id: values.default_unit_id,
        group_id: values.group_id,
        notes: trimmedNotes,
      }
      createMut.mutate(payload, {
        onSuccess: () => {
          toast.success(m.common.created)
          onSuccess()
        },
        onError: applyApiError,
      })
    } else {
      const payload: MaterialUpdate = {
        code: trimmedCode === '' ? undefined : trimmedCode,
        name: trimmedName,
        default_unit_id: values.default_unit_id,
        group_id: values.group_id,
        notes: trimmedNotes,
        is_active: values.is_active,
      }
      updateMut.mutate(payload, {
        onSuccess: () => {
          toast.success(m.common.saved)
          onSuccess()
        },
        onError: applyApiError,
      })
    }
  })

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate>
      <p className="text-xs text-muted-foreground" role="note">
        {m.common.materialGlobalHint}
      </p>
      <FormField label={m.fields.code} htmlFor="material-code" error={errors.code?.message}>
        <Input
          id="material-code"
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
        htmlFor="material-name"
        required
        error={errors.name?.message}
      >
        <Input id="material-name" autoComplete="off" aria-required {...register('name')} />
      </FormField>

      <FormField
        label={m.fields.unit}
        htmlFor="material-unit"
        error={errors.default_unit_id?.message}
      >
        <Controller
          control={control}
          name="default_unit_id"
          render={({ field }) => (
            <UnitPicker
              id="material-unit"
              name={field.name}
              value={field.value}
              onChange={field.onChange}
            />
          )}
        />
      </FormField>

      <FormField
        label="Папка (глобальна)"
        htmlFor="material-group"
        error={errors.group_id?.message}
      >
        <Controller
          control={control}
          name="group_id"
          render={({ field }) => (
            <NomenclatureGroupPicker
              id="material-group"
              name={field.name}
              projectId={null}
              value={field.value}
              onChange={field.onChange}
              placeholder="Без папки"
            />
          )}
        />
      </FormField>

      <FormField label={m.fields.notes} htmlFor="material-notes" error={errors.notes?.message}>
        <textarea
          id="material-notes"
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
              id="material-is-active"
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
