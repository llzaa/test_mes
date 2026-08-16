import { messages } from '@/lib/i18n/messages'

function defaultMessage(status: number): string {
  return (messages.errors.byStatus as Record<number, string>)[status] ?? messages.errors.unknown
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly errors: Record<string, string[]>,
    public readonly nonFieldErrors: string[],
    /**
     * Raw response body, preserved verbatim so callers can read non-envelope
     * keys the canonical `{errors: ...}` shape doesn't carry. Phase 3 BOM
     * cycle responses surface `cycle_path: [code, ...]` as a top-level key
     * (see `apps/common/exception_handlers.py::extract_cycle_response`);
     * `extractCyclePath` (`features/bom/queries/nomenclature-mutations.ts`)
     * reads it from here.
     */
    public readonly body: unknown = null,
  ) {
    const fallback = nonFieldErrors[0] ?? Object.values(errors)[0]?.[0] ?? defaultMessage(status)
    super(fallback)
    this.name = 'ApiError'
  }
}

export function parseApiError(response: Response, body: unknown): ApiError {
  if (typeof body === 'object' && body !== null) {
    // Canonical envelope: { errors: { field: [...], non_field_errors: [...] } }
    if (
      'errors' in body &&
      typeof (body as { errors: unknown }).errors === 'object' &&
      (body as { errors: unknown }).errors !== null
    ) {
      const errs = (body as { errors: Record<string, string[]> }).errors
      const { non_field_errors = [], ...fieldErrors } = errs
      return new ApiError(response.status, fieldErrors, non_field_errors, body)
    }
    // Ninja default for raised HttpError / unhandled exceptions: { detail: "msg" }.
    // Surface the message verbatim instead of falling back to a generic status copy.
    if ('detail' in body && typeof (body as { detail: unknown }).detail === 'string') {
      const detail = (body as { detail: string }).detail
      if (detail.length > 0) return new ApiError(response.status, {}, [detail], body)
    }
    // DRF-style { message: "msg" } — same idea, kept for resilience.
    if ('message' in body && typeof (body as { message: unknown }).message === 'string') {
      const msg = (body as { message: string }).message
      if (msg.length > 0) return new ApiError(response.status, {}, [msg], body)
    }
  }
  return new ApiError(response.status, {}, [defaultMessage(response.status)], body)
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError
}

/**
 * Aggregates ALL ApiError messages (non_field + field-specific) into a single
 * human-readable string for toasts. For non-ApiError throwables, falls back
 * to .message or to the canonical "unknown" copy. Single source of truth —
 * every mutation hook should pipe its onError → formatApiError(err).
 */
export function formatApiError(err: unknown): string {
  if (isApiError(err)) {
    const parts: string[] = [...err.nonFieldErrors]
    for (const [field, msgs] of Object.entries(err.errors)) {
      for (const msg of msgs) parts.push(`${field}: ${msg}`)
    }
    if (parts.length > 0) return parts.join(' • ')
    return defaultMessage(err.status)
  }
  if (err instanceof Error && err.message) return err.message
  return messages.errors.unknown
}
