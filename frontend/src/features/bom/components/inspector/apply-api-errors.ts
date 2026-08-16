import { ApiError } from '@/lib/api/error'
import type { FieldPath, FieldValues, UseFormSetError } from 'react-hook-form'

/** Outcome of mapping an API error onto a form. Tests assert on this so we
 *  don't have to introspect closures, and call sites still get a single
 *  imperative call. */
export interface ApiErrorMapResult {
  /** Field-name → message pairs that were applied via `setError`. Useful for
   *  tests; production code ignores it. */
  fieldErrors: Record<string, string>
  /** Banner message that should be surfaced (toast / top-of-sheet alert) — first
   *  `non_field_errors` entry, or a localized fallback if nothing else
   *  matched. */
  banner: string | null
  /** Whether the input was a recognised `ApiError` instance. False for
   *  network / parse / unexpected errors. */
  recognised: boolean
}

/**
 * Maps a thrown error from a mutation onto an RHF form. Centralises the
 * 400/409 envelope handling so each `*-form.tsx` doesn't reimplement it.
 *
 * - Field-level entries in `error.errors` whose key matches one of
 *   `formFields` get applied via `setError(field, ...)` with the FIRST
 *   message from the list.
 * - Field-level entries that don't match `formFields` are silently dropped;
 *   the form should then surface the banner if any.
 * - `non_field_errors[0]` becomes the banner; a localised
 *   `genericBannerFallback` is returned only when nothing was mapped AND
 *   no banner was set.
 * - Non-ApiError throwables collapse to the fallback banner.
 *
 * The shape returned is what the caller toasts / renders — the function
 * itself doesn't know about `sonner`, keeping it pure for tests.
 */
export function applyApiErrors<T extends FieldValues>(
  err: unknown,
  formFields: ReadonlySet<string>,
  setError: UseFormSetError<T>,
  genericBannerFallback: string,
): ApiErrorMapResult {
  if (!(err instanceof ApiError)) {
    return { fieldErrors: {}, banner: genericBannerFallback, recognised: false }
  }

  const fieldErrors: Record<string, string> = {}
  for (const [field, list] of Object.entries(err.errors)) {
    const msg = list?.[0]
    if (!msg) continue
    if (formFields.has(field)) {
      setError(field as FieldPath<T>, { type: 'server', message: msg })
      fieldErrors[field] = msg
    }
  }

  const explicit = err.nonFieldErrors[0] ?? null
  const mappedAny = Object.keys(fieldErrors).length > 0

  // Three cases:
  //  - non_field_errors[0] present → banner is that message (always)
  //  - no field mapping AND no banner → fall back to a localised generic copy
  //  - field mapping happened with no banner → null banner (silent toast)
  let banner: string | null
  if (explicit) {
    banner = explicit
  } else if (!mappedAny) {
    banner = genericBannerFallback
  } else {
    banner = null
  }

  return { fieldErrors, banner, recognised: true }
}
