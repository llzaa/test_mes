import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Popover,
  PopoverContent,
  PopoverDescription,
  PopoverHeader,
  PopoverTitle,
  PopoverTrigger,
} from '@/components/ui/popover'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { type WoCreateInput, woCreateSchema } from '@/features/work-orders/schemas/wo-create.schema'
import { ApiError } from '@/lib/api/error'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Loader2, Plus, Scissors, Zap } from 'lucide-react'
import { useState } from 'react'
import { type FieldPath, useForm } from 'react-hook-form'
import { toast } from 'sonner'

import { useCreateWorkOrder } from '../hooks/use-create-wo'

interface WoCreatePopoverProps {
  /**
   * Optional pre-selected project. Якщо передано — picker не показуємо,
   * лише дата. Якщо null — picker додається у верхньому рядку форми
   * (для глобальної кнопки на `/work-orders/`).
   */
  projectId?: number | null
  /** Called after a successful create so the parent can navigate / refresh. */
  onCreated?: (wo: WorkOrderOut) => void
}

function todayIso(): string {
  // Local-tz date in YYYY-MM-DD — matches the work_date field on the WO model.
  const d = new Date()
  const yyyy = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

/**
 * `Create Work Order` popover.
 *
 * - Якщо `projectId` передано — форма: тип + work_date.
 * - Якщо `projectId == null` — додається project picker (глобальний flow).
 *
 * Тип наряду обирається сегментованим перемикачем (порізка / зварювання).
 * Для cutter на submit інжектяться kerf-дефолти (щоб задовольнити
 * `WorkOrder.clean()`); welder їх не має.
 */
export function WoCreatePopover({ projectId, onCreated }: WoCreatePopoverProps) {
  const [open, setOpen] = useState(false)
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button>
          <Plus className="mr-1 size-4" />
          {messages.workOrders.create}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[420px] max-w-[calc(100vw-2rem)]">
        <WoCreateForm
          projectId={projectId ?? null}
          onClose={() => setOpen(false)}
          onCreated={onCreated}
        />
      </PopoverContent>
    </Popover>
  )
}

interface WoCreateFormProps {
  projectId: number | null
  onClose: () => void
  onCreated?: (wo: WorkOrderOut) => void
}

function WoCreateForm({ projectId, onClose, onCreated }: WoCreateFormProps) {
  // Project picker лише коли проєкт не пре-заданий
  const { data: projects } = useSuspenseQuery(projectsListQuery())

  const {
    register,
    handleSubmit,
    setError,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<WoCreateInput>({
    resolver: zodResolver(woCreateSchema),
    defaultValues: {
      project_id: projectId ?? (undefined as unknown as number),
      work_order_type: 'cutter',
      work_date: todayIso(),
    },
  })

  const selectedProjectId = watch('project_id')
  const selectedType = watch('work_order_type')

  const mutation = useCreateWorkOrder({
    onSuccess: (wo) => {
      reset()
      onClose()
      toast.success(messages.woCreate.success)
      // Defer navigation to next microtask so popover close animation
      // completes (and Radix portal unmounts) before route change steals
      // the parent — інакше popover лишається відкритим візуально.
      queueMicrotask(() => onCreated?.(wo))
    },
    onError: (err) => {
      // 400 → field-level errors. 409 / non_field → toast.
      if (err instanceof ApiError) {
        let mapped = false
        for (const [field, list] of Object.entries(err.errors)) {
          const msg = list?.[0]
          if (!msg) continue
          if (field === 'project_id' || field === 'work_date') {
            setError(field as FieldPath<WoCreateInput>, { type: 'server', message: msg })
            mapped = true
          } else {
            // Unknown-to-form fields surface as a banner.
            toast.error(msg)
            mapped = true
          }
        }
        const banner = err.nonFieldErrors[0]
        if (banner) {
          toast.error(banner)
        } else if (!mapped) {
          toast.error(messages.woCreate.error)
        }
        return
      }
      toast.error(messages.woCreate.error)
    },
  })

  const onSubmit = handleSubmit((values) => {
    const base = {
      project_id: values.project_id,
      work_order_type: values.work_order_type,
      work_date: values.work_date,
    }
    if (values.work_order_type === 'cutter') {
      // Backend `WorkOrder.clean` rejects cutter WOs without
      // `kerf_mm`, `remnant_threshold_mm`, `allow_join_from_two`. Inject defaults.
      mutation.mutate({
        data: { ...base, kerf_mm: '3.00', remnant_threshold_mm: 500, allow_join_from_two: false },
      })
    } else {
      // Welder — без cut-параметрів (вузли складаються з деталей, без розкрою).
      mutation.mutate({ data: base })
    }
  })

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate>
      <PopoverHeader>
        <PopoverTitle>{messages.woCreate.title}</PopoverTitle>
        <PopoverDescription>{messages.woCreate.hint}</PopoverDescription>
      </PopoverHeader>

      {/* Тип наряду — сегментований перемикач */}
      <div className="space-y-1.5">
        <Label>{messages.woCreate.fields.type}</Label>
        <Tabs
          value={selectedType}
          onValueChange={(v) =>
            setValue('work_order_type', v as WoCreateInput['work_order_type'], {
              shouldValidate: true,
              shouldDirty: true,
            })
          }
        >
          <TabsList variant="pill" className="w-full">
            <TabsTrigger value="cutter" data-testid="wo-create-type-cutter">
              <Scissors className="size-4" />
              {messages.woType.cutter}
            </TabsTrigger>
            <TabsTrigger value="welder" data-testid="wo-create-type-welder">
              <Zap className="size-4" />
              {messages.woType.welder}
            </TabsTrigger>
          </TabsList>
        </Tabs>
        <p className="text-xs text-text-muted">{messages.woCreate.typeHints[selectedType]}</p>
      </div>

      {/* Project picker — лише коли не пре-задано */}
      {projectId == null && (
        <div className="space-y-2">
          <Label htmlFor="wo-create-project">
            Проєкт<span className="ml-1 text-destructive">*</span>
          </Label>
          <Select
            value={selectedProjectId ? String(selectedProjectId) : ''}
            onValueChange={(v) =>
              setValue('project_id', Number(v), { shouldValidate: true, shouldDirty: true })
            }
          >
            <SelectTrigger size="sm" className="w-full" id="wo-create-project">
              <SelectValue placeholder="Оберіть проєкт…" />
            </SelectTrigger>
            <SelectContent>
              {projects.map((p) => (
                <SelectItem key={p.id} value={String(p.id)}>
                  <span className="inline-flex items-baseline gap-2">
                    <span className="font-mono text-xs font-semibold text-accent">{p.code}</span>
                    <span className="text-xs text-text-secondary">{p.name}</span>
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.project_id && (
            <p className="text-sm text-destructive" role="alert">
              {errors.project_id.message}
            </p>
          )}
        </div>
      )}

      {/* Date */}
      <div className="space-y-2">
        <Label htmlFor="wo-create-work-date">{messages.woCreate.fields.workDate}</Label>
        <Input id="wo-create-work-date" type="date" {...register('work_date')} />
        {errors.work_date && (
          <p className="text-sm text-destructive" role="alert">
            {errors.work_date.message}
          </p>
        )}
      </div>

      <div className="flex justify-end gap-2 pt-1">
        <Button type="button" variant="outline" onClick={onClose} disabled={mutation.isPending}>
          {messages.common.cancel}
        </Button>
        <Button
          type="submit"
          disabled={mutation.isPending || !selectedProjectId}
          data-testid="wo-create-submit"
        >
          {mutation.isPending ? (
            <>
              <Loader2 className="mr-1 size-4 animate-spin" />
              {messages.woCreate.pending}
            </>
          ) : (
            messages.woCreate.submit
          )}
        </Button>
      </div>
    </form>
  )
}
