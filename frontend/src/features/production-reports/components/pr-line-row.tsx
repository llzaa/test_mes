import {
  DocInlineInput,
  DocLineDeleteButton,
  DocLineTableCell,
  DocLineTableRow,
  DocNumInput,
} from '@/components/documents'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { taskLinesQuery } from '@/features/work-orders/queries/work-order-detail-query'
import { useQuery } from '@tanstack/react-query'
import { type Control, Controller, useFormContext } from 'react-hook-form'
import type { PrFormInput } from '../schemas/production-report-form-schema'

interface PrLineRowProps {
  control: Control<PrFormInput>
  index: number
  /** WO id from the loaded PR record — task_lines picker scope. */
  workOrderId: number
  readonly: boolean
  onRemove: () => void
}

/**
 * Single PR line: task_line picker + produced qty + hours + notes + delete.
 *
 * Mirrors mockup `PrLineRow`
 * (`MES Design System/ui_kits/mes-app/screens/documents/ProductionReports.jsx:191`)
 * with the addition of hours/notes that map to backend
 * `ProductionReportLineIn`.
 */
export function PrLineRow({ control, index, workOrderId, readonly, onRemove }: PrLineRowProps) {
  const { register } = useFormContext<PrFormInput>()
  const tasks = useQuery(taskLinesQuery(workOrderId))
  const taskOptions = tasks.data ?? []

  return (
    <DocLineTableRow readonly={readonly}>
      <DocLineTableCell mono className="text-text-muted text-[11px]">
        {String(index + 1).padStart(2, '0')}
      </DocLineTableCell>

      <DocLineTableCell>
        <Controller
          control={control}
          name={`lines.${index}.task_line_id`}
          render={({ field }) => (
            <Select
              value={field.value ? String(field.value) : ''}
              onValueChange={(v) => field.onChange(Number(v))}
              disabled={readonly}
            >
              <SelectTrigger size="sm" className="w-full">
                <SelectValue placeholder="Завдання…" />
              </SelectTrigger>
              <SelectContent>
                {taskOptions.map((t) => (
                  <SelectItem key={t.id} value={String(t.id)}>
                    <span className="inline-flex items-baseline gap-2">
                      <span className="font-mono text-xs text-text-secondary">TL-{t.id}</span>
                      <span className="text-xs">
                        {t.part_name ??
                          (t.assembly_id != null ? `Вузол #${t.assembly_id}` : 'task')}
                        {' · '}план {t.quantity}
                      </span>
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        />
      </DocLineTableCell>

      <DocLineTableCell align="right">
        <DocNumInput
          {...register(`lines.${index}.produced_qty`)}
          type="number"
          min={0}
          disabled={readonly}
        />
      </DocLineTableCell>

      <DocLineTableCell align="right">
        <DocNumInput
          {...register(`lines.${index}.hours_spent`)}
          type="text"
          inputMode="decimal"
          placeholder="0.00"
          disabled={readonly}
        />
      </DocLineTableCell>

      <DocLineTableCell>
        <DocInlineInput
          {...register(`lines.${index}.notes`)}
          placeholder={readonly ? '' : '+ примітка'}
          disabled={readonly}
        />
      </DocLineTableCell>

      {!readonly && (
        <DocLineTableCell align="center">
          <DocLineDeleteButton onClick={onRemove} />
        </DocLineTableCell>
      )}
    </DocLineTableRow>
  )
}
