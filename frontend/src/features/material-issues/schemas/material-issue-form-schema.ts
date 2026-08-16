import type { MaterialIssueLineIn } from '@/lib/api/generated/types.ts/materialIssueLineIn'
import type { MaterialIssueOut } from '@/lib/api/generated/types.ts/materialIssueOut'
import { z } from 'zod'

/**
 * Zod schema for `MaterialIssueNote` editor (ADR-0003 Iter 2 split).
 *
 * Each line points at one of three target IDs (material_stock_lot,
 * material_stock_item, stock_lot) — Zod's `superRefine` enforces
 * exactly-one. Mockup line kinds map as:
 *  - material  → material_stock_lot_id
 *  - remnant   → material_stock_item_id (qty fixed to 1)
 *  - part / assembly → stock_item_id
 */

export const minLineKindSchema = z.enum(['material', 'remnant', 'part', 'assembly'])

export const minLineSchema = z
  .object({
    kind: minLineKindSchema,
    target_id: z.coerce.number().int().positive({ message: 'Виберіть лот' }),
    qty_issued: z.coerce.number().int().min(1, { message: 'Не менше 1' }),
    notes: z.string().default(''),
    lot_substituted: z.boolean().default(false),
    substitution_reason: z.string().default(''),
  })
  .superRefine((line, ctx) => {
    if (line.kind === 'remnant' && line.qty_issued !== 1) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: 'Обрізок — рівно 1',
        path: ['qty_issued'],
      })
    }
    if (line.lot_substituted && !line.substitution_reason.trim()) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Обов'язково при підстановці",
        path: ['substitution_reason'],
      })
    }
  })

export const minFormSchema = z.object({
  issue_date: z.string().min(1, { message: 'Виберіть дату' }),
  recipient_id: z.coerce.number().int().positive({ message: 'Виберіть одержувача' }),
  notes: z.string().default(''),
  lines: z.array(minLineSchema).min(1, { message: 'Додайте принаймні одну позицію' }),
})

export type MinFormInput = z.input<typeof minFormSchema>
export type MinFormOutput = z.output<typeof minFormSchema>

export function blankMinLine(): z.input<typeof minLineSchema> {
  return {
    kind: 'material',
    target_id: 0,
    qty_issued: 1,
    notes: '',
    lot_substituted: false,
    substitution_reason: '',
  }
}

export function recordToMinForm(r: MaterialIssueOut): MinFormInput {
  return {
    issue_date: r.issue_date,
    recipient_id: r.recipient_id,
    notes: r.notes ?? '',
    lines: r.lines.map((l) => ({
      kind: lineKindFromIds(l),
      target_id: l.material_stock_lot_id ?? l.material_stock_item_id ?? l.stock_item_id ?? 0,
      qty_issued: l.qty_issued,
      notes: l.notes ?? '',
      lot_substituted: l.lot_substituted ?? false,
      substitution_reason: l.substitution_reason ?? '',
    })),
  }
}

export function formToWireLines(data: MinFormOutput): MaterialIssueLineIn[] {
  return data.lines.map((l) => {
    const base = {
      qty_issued: l.qty_issued,
      lot_substituted: l.lot_substituted,
      substitution_reason: l.substitution_reason,
      notes: l.notes,
    }
    switch (l.kind) {
      case 'material':
        return { ...base, material_stock_lot_id: l.target_id }
      case 'remnant':
        return { ...base, material_stock_item_id: l.target_id }
      case 'part':
      case 'assembly':
        return { ...base, stock_item_id: l.target_id }
    }
  })
}

function lineKindFromIds(l: MaterialIssueOut['lines'][number]): z.input<typeof minLineKindSchema> {
  if (l.material_stock_lot_id != null) return 'material'
  if (l.material_stock_item_id != null) return 'remnant'
  return 'part'
}
