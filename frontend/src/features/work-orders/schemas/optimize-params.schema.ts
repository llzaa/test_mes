import { z } from 'zod'

/**
 * Cutter optimizer input schema (W4-B12, T4.7).
 *
 * Backend `WorkOrderUpdate` accepts the three fields persisted on the WO
 * itself (`kerf_mm`, `remnant_threshold_mm`, `allow_join_from_two`). The
 * optimize endpoint reads them off the WO at run time, so the modal
 * persists user-edited values via PUT before POSTing the optimize call.
 *
 * Numeric coercion: HTML `<input type="number">` emits a `string` from
 * RHF's `register()` (no automatic coercion). Empty string and
 * `null`/`undefined` collapse to `null` so a cleared field reads as
 * "no preference" rather than `0`.
 *
 * `z.preprocess` is intentionally NOT used here because it widens the
 * schema's input type to `unknown`, which breaks RHF's resolver typing
 * (`useForm<Input>` then can't reconcile defaults). Instead we use
 * `z.union` with a transform — the input type stays narrow
 * (`number | string | null`) and matches the values the form emits.
 */
const numericNullable = z
  .union([z.number(), z.string(), z.null()])
  .transform((v): number | null => {
    if (v === null || v === '') return null
    const n = typeof v === 'number' ? v : Number(v)
    return Number.isFinite(n) ? n : Number.NaN
  })

export const optimizeParamsSchema = z.object({
  kerf_mm: numericNullable.pipe(
    z
      .number({ message: 'Введіть число' })
      .nonnegative({ message: "Kerf не може бути від'ємним" })
      .max(50, { message: 'Kerf забагато великий (макс 50 мм)' })
      .nullable(),
  ),
  remnant_threshold_mm: numericNullable.pipe(
    z
      .number({ message: 'Введіть число' })
      .int({ message: 'Поріг має бути цілим числом' })
      .nonnegative({ message: "Поріг не може бути від'ємним" })
      .max(10000)
      .nullable(),
  ),
  allow_join_from_two: z.boolean().nullable(),
})

/** Form-side type — what RHF receives via `register`/`Controller`. */
export type OptimizeParamsInput = z.input<typeof optimizeParamsSchema>
/** Validated/coerced output — what `handleSubmit` hands to the submit callback. */
export type OptimizeParamsOutput = z.output<typeof optimizeParamsSchema>
