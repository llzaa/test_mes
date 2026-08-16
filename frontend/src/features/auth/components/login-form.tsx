import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { messages } from '@/lib/i18n/messages'
import { useActionState } from 'react'
import { loginAction } from '../api/auth-mutations'

export function LoginForm() {
  const [state, action, isPending] = useActionState(loginAction, { error: null })

  return (
    <form action={action} noValidate className="flex flex-col gap-3.5">
      <div className="flex flex-col gap-2">
        <Label htmlFor="email">{messages.auth.email}</Label>
        <Input id="email" name="email" type="email" required autoFocus autoComplete="email" />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="password">{messages.auth.password}</Label>
        <Input
          id="password"
          name="password"
          type="password"
          required
          autoComplete="current-password"
        />
      </div>
      {/* MES login CTA — handoff Login.jsx button is taller (44px) with 14px /
          weight 600 type and 0.6rem corners. The default Button size renders
          ~28px, far too small for a hero CTA, so override inline. */}
      <Button
        type="submit"
        disabled={isPending}
        className="mt-1 h-11 rounded-[8.4px] text-base font-semibold"
      >
        {isPending ? messages.common.loading : messages.auth.login}
      </Button>
      {state.error && (
        <p role="alert" className="text-sm text-destructive">
          {state.error}
        </p>
      )}
    </form>
  )
}
