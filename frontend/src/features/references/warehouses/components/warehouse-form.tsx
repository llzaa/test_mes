import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import { FormField } from '@/features/bom/components/inspector/form-field'
import type { WarehouseCreate, WarehouseOut, WarehouseUpdate } from '@/features/references/api'
import { ApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { useNavigate } from '@tanstack/react-router'
import { Loader2 } from 'lucide-react'
import { Suspense } from 'react'
import { Controller, type Resolver, type SubmitHandler, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import * as z from 'zod'

import { useCreateWarehouse, useUpdateWarehouse } from '../queries/use-warehouse-mutations'
import { WarehouseResponsibleSelect } from './warehouse-responsible-select'

/**
 * Warehouse form values mirror the backend `WarehouseIn` schema 1-to-1 with
 * one nuance: `responsible_id` is `number | null` here so the placeholder
 * `<option value="">` can sit as the initial value before the user picks an
 * actual responsible. The schema then rejects the `null` at submit time,
 * mapping cleanly onto the required `responsible_id: int` on the wire.
 */
function buildSchema() {
  const v = messages.references.warehouses.validation
  return z.object({
    code: z.string().trim().min(1, v.codeRequired).max(32),
    name: z.string().trim().min(1, v.nameRequired).max(255),
    responsible_id: z
      .number({ message: v.responsibleRequired })
      .int()
      .positive(v.responsibleRequired),
    notes: z.string().max(2000),
    is_active: z.boolean(),
  })
}

export type WarehouseFormValues = {
  code: string
  name: string
  responsible_id: number | null
  notes: string
  is_active: boolean
}

const FORM_FIELDS = new Set<keyof WarehouseFormValues>([
  'code',
  'name',
  'responsible_id',
  'notes',
  'is_active',
])

interface WarehouseFormProps {
  mode: 'create' | 'edit'
  initialValues?: WarehouseOut
}

export function WarehouseForm({ mode, initialValues }: WarehouseFormProps) {
  const m = messages.references.warehouses
  const common = messages.references.common
  const create = useCreateWarehouse()
  const update = useUpdateWarehouse()
  const navigate = useNavigate()
  const schema = buildSchema()

  const defaults: WarehouseFormValues =
    mode === 'edit' && initialValues
      ? {
          code: initialValues.code,
          name: initialValues.name,
          responsible_id: initialValues.responsible_id,
          notes: initialValues.notes,
          is_active: initialValues.is_active,
        }
      : {
          code: '',
          name: '',
          responsible_id: null,
          notes: '',
          is_active: true,
        }

  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<WarehouseFormValues>({
    defaultValues: defaults,
    resolver: zodResolver(schema) as Resolver<WarehouseFormValues>,
  })

  const goBack = () => {
    navigate({ to: '/references/warehouses/' })
  }

  const handleApiError = (err: unknown) => {
    if (err instanceof ApiError) {
      let mappedAny = false
      for (const [field, list] of Object.entries(err.errors)) {
        const first = list?.[0]
        if (!first) continue
        if (FORM_FIELDS.has(field as keyof WarehouseFormValues)) {
          setError(field as keyof WarehouseFormValues, { type: 'server', message: first })
          mappedAny = true
        }
      }
      const banner = err.nonFieldErrors[0]
      // 409 з {detail:...} → unique-constraint на `code` (єдиний unique у моделі).
      // Інакше користувач бачить тільки fleeting toast і не розуміє, що не так.
      if (err.status === 409 && !mappedAny && banner) {
        setError('code', { type: 'server', message: banner })
        mappedAny = true
      }
      if (banner) toast.error(banner)
      else if (!mappedAny) toast.error(common.saveError)
      return
    }
    toast.error(common.saveError)
  }

  const onSubmit: SubmitHandler<WarehouseFormValues> = async (values) => {
    if (values.responsible_id == null) {
      setError('responsible_id', {
        type: 'manual',
        message: m.validation.responsibleRequired,
      })
      return
    }
    try {
      if (mode === 'create') {
        const payload: WarehouseCreate = {
          code: values.code.trim(),
          name: values.name.trim(),
          responsible_id: values.responsible_id,
          notes: values.notes,
          is_active: values.is_active,
        }
        await create.mutateAsync(payload)
        toast.success(common.created)
      } else if (initialValues) {
        const payload: WarehouseUpdate = {
          code: values.code.trim(),
          name: values.name.trim(),
          responsible_id: values.responsible_id,
          notes: values.notes,
          is_active: values.is_active,
        }
        await update.mutateAsync({ id: initialValues.id, payload })
        toast.success(common.saved)
      }
      goBack()
    } catch (err) {
      handleApiError(err)
    }
  }

  const pending = create.isPending || update.isPending || isSubmitting

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-5" noValidate>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <FormField label={m.forms.code} htmlFor="wh-code" error={errors.code?.message} required>
          <Input
            id="wh-code"
            autoComplete="off"
            autoFocus={mode === 'create'}
            aria-invalid={errors.code ? true : undefined}
            aria-required="true"
            {...register('code')}
          />
        </FormField>

        <FormField label={m.forms.name} htmlFor="wh-name" error={errors.name?.message} required>
          <Input
            id="wh-name"
            autoComplete="off"
            aria-invalid={errors.name ? true : undefined}
            aria-required="true"
            {...register('name')}
          />
        </FormField>

        <FormField
          label={m.forms.responsible}
          htmlFor="wh-responsible"
          error={errors.responsible_id?.message}
          required
        >
          <Controller
            control={control}
            name="responsible_id"
            render={({ field }) => (
              <Suspense
                fallback={<div className="h-9 w-full animate-pulse rounded-md bg-muted/50" />}
              >
                <WarehouseResponsibleSelect
                  id="wh-responsible"
                  value={field.value}
                  onChange={field.onChange}
                  aria-invalid={errors.responsible_id ? true : undefined}
                />
              </Suspense>
            )}
          />
        </FormField>
      </div>

      <FormField label={m.forms.notes} htmlFor="wh-notes" error={errors.notes?.message}>
        <textarea
          id="wh-notes"
          rows={3}
          className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
          {...register('notes')}
        />
      </FormField>

      <Controller
        control={control}
        name="is_active"
        render={({ field }) => (
          <IsActiveSwitchField id="wh-active" value={field.value} onChange={field.onChange} />
        )}
      />

      <div className="flex items-center justify-end gap-2 pt-2">
        <Button type="button" variant="ghost" onClick={goBack} disabled={pending}>
          {common.cancel}
        </Button>
        <Button type="submit" disabled={pending}>
          {pending ? (
            <>
              <Loader2 size={14} className="mr-1 animate-spin" />
              {common.saving}
            </>
          ) : (
            common.save
          )}
        </Button>
      </div>
    </form>
  )
}
