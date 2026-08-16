import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import { Label } from '@/components/ui/label'
import { currentUserQuery } from '@/features/auth/queries/current-user-query'
import type { UserOutFull } from '@/features/references/api'
import { formatApiError, isApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { useQuery } from '@tanstack/react-query'
import { Suspense, useEffect, useState } from 'react'
import { toast } from 'sonner'

import { PositionSelect } from './position-select'
import { useUpdateUser } from './use-user-mutations'

interface Props {
  user: UserOutFull | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UserEditDialog({ user, open, onOpenChange }: Props) {
  const [tabNo, setTabNo] = useState('')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [patronymic, setPatronymic] = useState('')
  const [positionId, setPositionId] = useState<number | null>(null)
  const [isActive, setIsActive] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const update = useUpdateUser()
  const { data: me } = useQuery(currentUserQuery())
  const m = messages.references

  useEffect(() => {
    if (open && user) {
      setTabNo(user.tab_no)
      setFirstName(user.first_name)
      setLastName(user.last_name)
      setPatronymic(user.patronymic)
      setPositionId(user.position_id)
      setIsActive(user.is_active)
      setErrors({})
    }
  }, [open, user])

  if (!user) return null

  const isSelf = me?.user?.id === user.id

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await update.mutateAsync({
        id: user.id,
        payload: {
          tab_no: tabNo.trim(),
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          patronymic: patronymic.trim(),
          position_id: positionId,
          is_active: isActive,
        },
      })
      toast.success(m.common.saved)
      onOpenChange(false)
    } catch (err) {
      if (isApiError(err)) {
        const fe: Record<string, string> = {}
        for (const [k, msgs] of Object.entries(err.errors)) {
          if (msgs?.[0]) fe[k] = msgs[0]
        }
        if (Object.keys(fe).length > 0) {
          setErrors(fe)
          return
        }
      }
      toast.error(formatApiError(err))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            <span className="font-mono text-xs text-muted-foreground">{user.tab_no}</span> ·{' '}
            {user.full_name || '—'}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="usr-tab">{m.users.forms.tab_no}</Label>
            <Input
              id="usr-tab"
              value={tabNo}
              onChange={(e) => setTabNo(e.target.value)}
              aria-invalid={errors.tab_no ? true : undefined}
            />
            {errors.tab_no ? <p className="text-xs text-destructive">{errors.tab_no}</p> : null}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="space-y-2">
              <Label htmlFor="usr-last">{m.users.forms.lastName}</Label>
              <Input id="usr-last" value={lastName} onChange={(e) => setLastName(e.target.value)} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="usr-first">{m.users.forms.firstName}</Label>
              <Input
                id="usr-first"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="usr-patr">{m.users.forms.patronymic}</Label>
              <Input
                id="usr-patr"
                value={patronymic}
                onChange={(e) => setPatronymic(e.target.value)}
              />
            </div>
          </div>
          <div className="space-y-2">
            <Label htmlFor="usr-pos">{m.users.forms.position}</Label>
            <Suspense
              fallback={<div className="h-9 w-full animate-pulse rounded-md bg-muted/50" />}
            >
              <PositionSelect id="usr-pos" value={positionId} onChange={setPositionId} />
            </Suspense>
          </div>
          <IsActiveSwitchField
            id="usr-active"
            value={isActive}
            onChange={setIsActive}
            disabled={isSelf}
          />
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={update.isPending}
            >
              {m.common.cancel}
            </Button>
            <Button type="submit" disabled={update.isPending}>
              {update.isPending ? m.common.saving : m.common.save}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
