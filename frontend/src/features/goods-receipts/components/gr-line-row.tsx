import {
  DocInlineInput,
  DocLineDeleteButton,
  DocLineTableCell,
  DocLineTableRow,
  DocNumInput,
} from '@/components/documents'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { materialCatalogQuery } from '@/features/references/queries/material-catalog-query'
import { messages } from '@/lib/i18n/messages'
import { useQuery } from '@tanstack/react-query'
import { type Control, Controller, useWatch } from 'react-hook-form'
import type { GrFormInput } from '../schemas/goods-receipt-form-schema'

interface GrLineRowProps {
  control: Control<GrFormInput>
  index: number
  /** Top-level project_id (RHF watch) — drives part/assembly picker scope. */
  projectId: number | null
  /** Posted state freezes inputs. */
  readonly: boolean
  onRemove: () => void
}

/**
 * Single GR line: kind switcher + target picker + qty / length / weight /
 * is_remnant / notes / delete. Length and is_remnant only enabled when
 * `kind === 'material'`.
 *
 * Mirrors mockup `GrLineRow`
 * (`MES Design System/ui_kits/mes-app/screens/documents/GoodsReceipts.jsx:183`).
 *
 * MVP target picker: Select for material kind (full catalog list), plain
 * Input for part/assembly id. Fancy combobox with q-search is a follow-up.
 */
export function GrLineRow({ control, index, projectId, readonly, onRemove }: GrLineRowProps) {
  const kind = useWatch({ control, name: `lines.${index}.kind` })
  const isMaterial = kind === 'material'

  // Materials are project-agnostic per `materialCatalogQuery` doc. Always loaded.
  const materials = useQuery({
    ...materialCatalogQuery(projectId ?? 0),
    enabled: kind === 'material',
  })

  return (
    <DocLineTableRow readonly={readonly}>
      {/* # */}
      <DocLineTableCell mono className="text-text-muted text-[11px]">
        {String(index + 1).padStart(2, '0')}
      </DocLineTableCell>

      {/* Kind */}
      <DocLineTableCell>
        <Controller
          control={control}
          name={`lines.${index}.kind`}
          render={({ field }) => (
            <Select
              value={field.value}
              onValueChange={(v) => {
                field.onChange(v)
                // Reset target_id when kind changes so we don't pass a stale FK.
                ;(field as unknown as { onChange: (v: unknown) => void }).onChange
              }}
              disabled={readonly}
            >
              <SelectTrigger size="sm" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="material">
                  {messages.goodsReceipts.form.targetMaterial}
                </SelectItem>
                <SelectItem value="part">{messages.goodsReceipts.form.targetPart}</SelectItem>
                <SelectItem value="assembly">
                  {messages.goodsReceipts.form.targetAssembly}
                </SelectItem>
              </SelectContent>
            </Select>
          )}
        />
      </DocLineTableCell>

      {/* Target */}
      <DocLineTableCell>
        {isMaterial ? (
          <Controller
            control={control}
            name={`lines.${index}.target_id`}
            render={({ field }) => (
              <Select
                value={field.value ? String(field.value) : ''}
                onValueChange={(v) => field.onChange(Number(v))}
                disabled={readonly}
              >
                <SelectTrigger size="sm" className="w-full">
                  <SelectValue placeholder={messages.goodsReceipts.form.targetMaterial} />
                </SelectTrigger>
                <SelectContent>
                  {(materials.data ?? []).map((m) => (
                    <SelectItem key={m.id} value={String(m.id)}>
                      <span className="inline-flex items-baseline gap-2">
                        <span className="font-mono text-xs font-semibold text-accent">
                          {m.code}
                        </span>
                        <span className="text-xs text-text-secondary">{m.name}</span>
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          />
        ) : (
          <Controller
            control={control}
            name={`lines.${index}.target_id`}
            render={({ field }) => (
              <DocInlineInput
                type="number"
                inputMode="numeric"
                placeholder={
                  projectId
                    ? messages.goodsReceipts.form.itemId
                    : messages.goodsReceipts.form.project
                }
                value={field.value == null ? '' : String(field.value)}
                onChange={(e) => field.onChange(Number(e.target.value))}
                disabled={readonly || !projectId}
              />
            )}
          />
        )}
      </DocLineTableCell>

      {/* Qty */}
      <DocLineTableCell align="right" mono>
        <Controller
          control={control}
          name={`lines.${index}.qty`}
          render={({ field }) => (
            <DocNumInput
              min={1}
              value={field.value == null ? '' : String(field.value)}
              onChange={(e) => field.onChange(Number(e.target.value))}
              disabled={readonly}
            />
          )}
        />
      </DocLineTableCell>

      {/* Length, mm — material only */}
      <DocLineTableCell align="right" mono>
        {isMaterial ? (
          <Controller
            control={control}
            name={`lines.${index}.length_mm`}
            render={({ field }) => (
              <DocNumInput
                min={0}
                placeholder="—"
                value={(field.value as number | string | null) ?? ''}
                onChange={(e) =>
                  field.onChange(e.target.value === '' ? null : Number(e.target.value))
                }
                disabled={readonly}
              />
            )}
          />
        ) : (
          <span className="italic text-text-muted">—</span>
        )}
      </DocLineTableCell>

      {/* Weight, kg */}
      <DocLineTableCell align="right" mono>
        <Controller
          control={control}
          name={`lines.${index}.weight_kg`}
          render={({ field }) => (
            <DocNumInput
              step="0.01"
              min={0}
              placeholder="—"
              value={(field.value as number | string | null) ?? ''}
              onChange={(e) =>
                field.onChange(e.target.value === '' ? null : Number(e.target.value))
              }
              disabled={readonly}
            />
          )}
        />
      </DocLineTableCell>

      {/* is_remnant (material only) */}
      <DocLineTableCell align="center">
        {isMaterial ? (
          <Controller
            control={control}
            name={`lines.${index}.is_remnant`}
            render={({ field }) => (
              <Checkbox
                checked={field.value}
                onCheckedChange={(v) => field.onChange(v === true)}
                disabled={readonly}
                aria-label={messages.goodsReceipts.form.isRemnant}
              />
            )}
          />
        ) : (
          <span className="italic text-text-muted">—</span>
        )}
      </DocLineTableCell>

      {/* Notes */}
      <DocLineTableCell>
        <Controller
          control={control}
          name={`lines.${index}.notes`}
          render={({ field }) => (
            <DocInlineInput
              type="text"
              value={field.value ?? ''}
              onChange={field.onChange}
              disabled={readonly}
              placeholder={messages.goodsReceipts.form.lineNotes}
            />
          )}
        />
      </DocLineTableCell>

      {/* Delete */}
      <DocLineTableCell align="center">
        {!readonly && <DocLineDeleteButton onClick={onRemove} />}
      </DocLineTableCell>
    </DocLineTableRow>
  )
}
