/**
 * Auth domain types.
 *
 * Match the actual `UserResponse` shape from `apps/core/api.py` — orval
 * typed the auth/me response body as `void`, so this file is the
 * source-of-truth contract for what the runtime body really looks like.
 * Snake-case fields mirror the Pydantic schema (`first_name`,
 * `last_name`, `is_staff`); previous camelCase here was wishful thinking
 * that no consumer ever exercised.
 */
export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
  is_staff: boolean
}

/** Shape of GET /auth/me response body */
export interface AuthStatus {
  authenticated: boolean
  user: User | null
}

interface LoginPayload {
  email: string
  password: string
}

export interface LoginActionState {
  error: string | null
}
