import { ensureCsrf, safeRedirect } from '@/lib/api/auth'
import { isApiError } from '@/lib/api/error'
import { appsCoreApiAuthLogin } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { loginSchema } from '../schemas/login.schema'
import type { LoginActionState } from '../types'

/**
 * Backend POST /auth/login returns HTTP 200 regardless of credential validity:
 *   success → { success: true, user: {...} }
 *   invalid → { success: false, error: "Невірний email або пароль" }
 * customFetch does NOT throw on a 200-with-false body — we must inspect it.
 */
type LoginResponseBody = { success: true } | { success: false; error: string }

export async function loginAction(
  _prevState: LoginActionState,
  formData: FormData,
): Promise<LoginActionState> {
  const raw = Object.fromEntries(formData)
  const parsed = loginSchema.safeParse(raw)
  if (!parsed.success) {
    const firstError = parsed.error.issues[0]?.message ?? messages.errors.validationFailed
    return { error: firstError }
  }

  try {
    // CSRF cookie may be absent on cold session — warm it before POST.
    await ensureCsrf()
    // appsCoreApiAuthLogin(loginPayload, options?) — body as first arg directly.
    const res = await appsCoreApiAuthLogin(parsed.data)

    // customFetch returns the raw JSON body directly (not wrapped in {data, status}).
    // Cast res to the actual runtime shape from the backend.
    const body = res as unknown as LoginResponseBody
    if (!body?.success) {
      const errMsg = (body as { success: false; error: string } | undefined)?.error
      return { error: errMsg ?? messages.auth.loginError }
    }

    // Validate redirect param against open-redirect XSS.
    const params = new URLSearchParams(window.location.search)
    const redirect = safeRedirect(params.get('redirect'))
    window.location.href = redirect
    return { error: null }
  } catch (error) {
    if (isApiError(error)) {
      if (error.status === 401 || error.status === 400) {
        return { error: messages.auth.loginError }
      }
      if (error.status === 429) {
        return { error: 'Забагато спроб. Спробуйте пізніше.' }
      }
      return { error: error.message }
    }
    return { error: messages.errors.network }
  }
}
