import type { ProductionReportLineIn } from '@/lib/api/generated/types.ts/productionReportLineIn'
import type { ProductionReportOut } from '@/lib/api/generated/types.ts/productionReportOut'
import { z } from 'zod'

/**
 * Zod schema mirroring `ProductionReportCreateIn` / `ProductionReportUpdateIn`.
 * Mockup `PrEditor` keeps the line shape minimal: task picker + produced
 * qty; we add hours + notes since the backend already supports them and
 * they're load-bearing for posting.
 */
export const prLineSchema = z.object({
  task_line_id: z.coerce.number().int().positive({ message: 'Виберіть завдання' }),
  produced_qty: z.coerce.number().int().min(0, { message: 'Не менше 0' }),
  hours_spent: z
    .string()
    .regex(/^\d+(\.\d{1,2})?$/, { message: 'Десятковий, до 2 знаків' })
    .default('0.00'),
  notes: z.string().default(''),
})

export const prFormSchema = z.object({
  shift_date: z.string().min(1, { message: 'Виберіть дату' }),
  notes: z.string().default(''),
  lines: z.array(prLineSchema).min(1, { message: 'Додайте принаймні одну позицію' }),
})

export type PrFormInput = z.input<typeof prFormSchema>
export type PrFormOutput = z.output<typeof prFormSchema>

export function blankPrLine(): z.input<typeof prLineSchema> {
  return {
    task_line_id: 0,
    produced_qty: 0,
    hours_spent: '0.00',
    notes: '',
  }
}

export function recordToPrForm(r: ProductionReportOut): PrFormInput {
  return {
    shift_date: r.shift_date,
    notes: r.notes ?? '',
    lines: r.lines.map((l) => ({
      task_line_id: l.task_line_id,
      produced_qty: l.produced_qty,
      hours_spent: String(l.hours_spent),
      notes: l.notes ?? '',
    })),
  }
}

export function formToWireLines(data: PrFormOutput): ProductionReportLineIn[] {
  return data.lines.map((l) => ({
    task_line_id: l.task_line_id,
    produced_qty: l.produced_qty,
    hours_spent: l.hours_spent,
    notes: l.notes,
  }))
}
