import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatApiError, isApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { Suspense, useEffect, useState } from 'react'
import { toast } from 'sonner'

import { PositionSelect } from './position-select'
import { useCreateUser } from './use-user-mutations'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UserCreateDialog({ open, onOpenChange }: Props) {
  const [tabNo, setTabNo] = useState('')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [patronymic, setPatronymic] = useState('')
  const [positionId, setPositionId] = useState<number | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useCreateUser()
  const m = messages.references

  useEffect(() => {
    if (open) {
      setTabNo('')
      setFirstName('')
      setLastName('')
      setPatronymic('')
      setPositionId(null)
      setErrors({})
    }
  }, [open])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!tabNo.trim()) {
      setErrors({ tab_no: messages.common.required })
      return
    }
    try {
      await create.mutateAsync({
        tab_no: tabNo.trim(),
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        patronymic: patronymic.trim(),
        position_id: positionId,
      })
      toast.success(m.common.created)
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
          <DialogTitle>{m.users.title}</DialogTitle>
          <DialogDescription>{m.users.noLoginHint}</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="usr-tab">{m.users.forms.tab_no}</Label>
            <Input
              id="usr-tab"
              autoFocus
              autoComplete="off"
              value={tabNo}
              onChange={(e) => {
                setTabNo(e.target.value)
                if (errors.tab_no) setErrors((p) => ({ ...p, tab_no: '' }))
              }}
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
            {errors.position_id ? (
              <p className="text-xs text-destructive">{errors.position_id}</p>
            ) : null}
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={create.isPending}
            >
              {m.common.cancel}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? m.common.saving : m.common.save}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
