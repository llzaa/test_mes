import { z } from 'zod'

/**
 * MVP `Create Work Order` form schema — bare minimum.
 *
 * Backend `WorkOrderCreate` accepts a wider payload (notes, kerf, etc.);
 * the create dialog only asks for type + date. `created_by` is set from the
 * request user. `work_order_type` обирається сегментованим перемикачем
 * (порізка / зварювання); для cutter на submit інжектяться kerf-дефолти.
 * Everything else is editable inline on the detail page after creation.
 */
export const woCreateSchema = z.object({
  project_id: z.number().int().positive(),
  work_order_type: z.enum(['cutter', 'welder']),
  work_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Дата у форматі РРРР-ММ-ДД'),
})

export type WoCreateInput = z.infer<typeof woCreateSchema>
