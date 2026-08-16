/**
 * Zod schema mirroring the backend `CutPlanReplaceIn` Pydantic shape.
 * Used by `useReplaceCutPlan` to validate payload before submission.
 */
import { z } from 'zod'

export const cutPlanReplacePlacementSchema = z.object({
  task_line_id: z.number().int().nullable(),
  part_id: z.number().int().positive(),
  length_mm: z.number().int().positive(),
  is_join_segment: z.boolean(),
  sort_order: z.number().int().min(0),
})

export const cutPlanReplaceLineSchema = z
  .object({
    source_material_stock_lot_id: z.number().int().nullable(),
    source_material_stock_item_id: z.number().int().nullable(),
    source_length_mm: z.number().int().positive(),
    placements: z.array(cutPlanReplacePlacementSchema),
    remnant_length_mm: z.number().int().nonnegative().nullable(),
    scrap_length_mm: z.number().int().nonnegative().nullable(),
    sort_order: z.number().int().min(0),
  })
  .refine(
    (line) =>
      (line.source_material_stock_lot_id == null) !== (line.source_material_stock_item_id == null),
    {
      message: 'Exactly one source (lot or msi) must be set',
      path: ['source_material_stock_lot_id'],
    },
  )
  .refine((line) => !(line.remnant_length_mm !== null && line.scrap_length_mm !== null), {
    message: 'remnant and scrap are mutually exclusive',
    path: ['remnant_length_mm'],
  })

export const cutPlanReplaceSchema = z.object({
  kerf_mm: z.number().nullable(),
  lines: z.array(cutPlanReplaceLineSchema),
})

export type CutPlanReplaceInput = z.input<typeof cutPlanReplaceSchema>
export type CutPlanReplaceOutput = z.output<typeof cutPlanReplaceSchema>
