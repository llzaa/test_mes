import type { GoodsReceiptCreateIn } from '@/lib/api/generated/types.ts/goodsReceiptCreateIn'
import type { GoodsReceiptLineIn } from '@/lib/api/generated/types.ts/goodsReceiptLineIn'
import type { GoodsReceiptOut } from '@/lib/api/generated/types.ts/goodsReceiptOut'
import { messages } from '@/lib/i18n/messages'
import { z } from 'zod'

/**
 * RHF + Zod schema for the GoodsReceipt editor.
 *
 * The mockup line model is target-keyed: `kind` selects which catalog
 * (material/part/assembly) the line points at, then `target_id` is the
 * picked id. We collapse to the backend's three-FK polymorphism
 * (`material_id` | `part_id` | `assembly_id`) at submit time.
 *
 * `length_mm` / `weight_kg` accept empty string (form field empty) and
 * coerce to `null` so the payload is well-formed. `is_remnant` is only
 * valid on material lines (cleaned to `false` for parts/assemblies in
 * the serializer below).
 */

const intOrNull = z
  .union([z.coerce.number().int().nonnegative(), z.literal('').transform(() => null)])
  .nullable()

const decimalOrNull = z
  .union([z.coerce.number().nonnegative(), z.literal('').transform(() => null)])
  .nullable()

export const grLineSchema = z
  .object({
    /** Stable client id for useFieldArray; not sent to backend. */
    rid: z.string(),
    kind: z.enum(['material', 'part', 'assembly']),
    target_id: z.coerce
      .number()
      .int()
      .positive({ message: messages.goodsReceipts.form.pickTarget }),
    qty: z.coerce.number().int().positive(),
    length_mm: intOrNull,
    weight_kg: decimalOrNull,
    is_remnant: z.boolean().default(false),
    notes: z.string().default(''),
  })
  .superRefine((line, ctx) => {
    if (line.is_remnant && line.kind !== 'material') {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['is_remnant'],
        message: messages.goodsReceipts.form.pickTarget,
      })
    }
  })

export const grFormSchema = z.object({
  project_id: z.coerce.number().int().positive(),
  /**
   * Optional — GR can be standalone (no WO) per ADR-0003 / AGENTS.md rule 12.
   * Empty string in the form coerces to `null`.
   */
  work_order_id: z
    .union([z.coerce.number().int().positive(), z.literal('').transform(() => null)])
    .nullable(),
  storekeeper_id: z.coerce.number().int().positive(),
  receipt_date: z.string().min(1),
  notes: z.string().default(''),
  lines: z.array(grLineSchema).min(1, messages.goodsReceipts.form.atLeastOneLine),
})

export type GrFormInput = z.input<typeof grFormSchema>
export type GrFormOutput = z.output<typeof grFormSchema>

/** Convert a form line to the wire-level GoodsReceiptLineIn (FK polymorphism). */
export function lineToWire(line: GrFormOutput['lines'][number]): GoodsReceiptLineIn {
  const onlyMaterial = line.kind === 'material'
  return {
    material_id: onlyMaterial ? line.target_id : null,
    part_id: line.kind === 'part' ? line.target_id : null,
    assembly_id: line.kind === 'assembly' ? line.target_id : null,
    qty: line.qty,
    length_mm: line.length_mm,
    width_mm: null,
    height_mm: null,
    weight_kg: line.weight_kg as GoodsReceiptLineIn['weight_kg'],
    is_remnant: onlyMaterial ? line.is_remnant : false,
    notes: line.notes,
  }
}

export function formToCreatePayload(form: GrFormOutput): GoodsReceiptCreateIn {
  return {
    project_id: form.project_id,
    work_order_id: form.work_order_id,
    storekeeper_id: form.storekeeper_id,
    receipt_date: form.receipt_date,
    notes: form.notes,
    lines: form.lines.map(lineToWire),
  }
}

/**
 * Build form defaults from the loaded GR record. Used to hydrate the editor
 * when the route has a `goodsReceiptId` param.
 */
export function recordToForm(gr: GoodsReceiptOut): GrFormInput {
  return {
    project_id: gr.project_id,
    work_order_id: gr.work_order_id ?? null,
    storekeeper_id: gr.storekeeper_id,
    receipt_date: gr.receipt_date,
    notes: gr.notes ?? '',
    lines: gr.lines.map((ln, idx) => ({
      rid: `L${ln.id ?? idx}`,
      kind:
        ln.material_id != null
          ? ('material' as const)
          : ln.part_id != null
            ? ('part' as const)
            : ('assembly' as const),
      target_id: (ln.material_id ?? ln.part_id ?? ln.assembly_id) as number,
      qty: ln.qty,
      length_mm: ln.length_mm,
      weight_kg: ln.weight_kg as GrFormInput['lines'][number]['weight_kg'],
      is_remnant: ln.is_remnant,
      notes: ln.notes ?? '',
    })),
  }
}

/** Generate a fresh blank line with a stable rid. */
export function blankLine(): GrFormInput['lines'][number] {
  return {
    rid: `L${crypto.randomUUID()}`,
    kind: 'material',
    target_id: undefined as unknown as number,
    qty: 1,
    length_mm: '',
    weight_kg: '',
    is_remnant: false,
    notes: '',
  }
}
