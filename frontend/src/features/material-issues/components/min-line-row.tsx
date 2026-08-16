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
import { type Control, Controller, useFormContext, useWatch } from 'react-hook-form'
import type { MinFormInput } from '../schemas/material-issue-form-schema'

interface MinLineRowProps {
  control: Control<MinFormInput>
  index: number
  readonly: boolean
  onRemove: () => void
}

const KIND_OPTIONS = [
  { value: 'material', label: 'Матеріал' },
  { value: 'remnant', label: 'Обрізок' },
  { value: 'part', label: 'Деталь' },
  { value: 'assembly', label: 'Вузол' },
] as const

/**
 * Single MIN line: kind switcher + target id (numeric input — MVP, future
 * upgrade to Combobox per mockup) + qty + notes + delete.
 *
 * Mockup `MinLineRow` uses 4 line kinds with Combobox pickers backed by
 * `MaterialStockLot` / `MaterialStockItem` / `StockLot` lists. Until those
 * picker endpoints land we use a numeric id input — operator must know
 * the lot/item id (visible in the inventory page). Switching kinds resets
 * target_id to 0 so a stale FK never leaks across kinds.
 */
export function MinLineRow({ control, index, readonly, onRemove }: MinLineRowProps) {
  const { register, setValue } = useFormContext<MinFormInput>()
  const kind = useWatch({ control, name: `lines.${index}.kind` })
  const isRemnant = kind === 'remnant'

  return (
    <DocLineTableRow readonly={readonly}>
      <DocLineTableCell mono className="text-text-muted text-[11px]">
        {String(index + 1).padStart(2, '0')}
      </DocLineTableCell>

      <DocLineTableCell>
        <Controller
          control={control}
          name={`lines.${index}.kind`}
          render={({ field }) => (
            <Select
              value={field.value}
              onValueChange={(v) => {
                field.onChange(v)
                setValue(`lines.${index}.target_id`, 0, { shouldDirty: true })
                if (v === 'remnant') {
                  setValue(`lines.${index}.qty_issued`, 1, { shouldDirty: true })
                }
              }}
              disabled={readonly}
            >
              <SelectTrigger size="sm" className="w-full">
                <SelectValue placeholder="Тип" />
              </SelectTrigger>
              <SelectContent>
                {KIND_OPTIONS.map((o) => (
                  <SelectItem key={o.value} value={o.value}>
                    {o.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        />
      </DocLineTableCell>

      <DocLineTableCell>
        <DocNumInput
          {...register(`lines.${index}.target_id`)}
          type="number"
          min={1}
          placeholder={kindHint(kind)}
          disabled={readonly}
        />
      </DocLineTableCell>

      <DocLineTableCell align="right">
        <DocNumInput
          {...register(`lines.${index}.qty_issued`)}
          type="number"
          min={1}
          max={isRemnant ? 1 : undefined}
          disabled={readonly || isRemnant}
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

function kindHint(kind: MinFormInput['lines'][number]['kind']): string {
  switch (kind) {
    case 'material':
      return 'MatLot ID'
    case 'remnant':
      return 'MatItem ID'
    case 'part':
    case 'assembly':
      return 'StockLot ID'
  }
}
