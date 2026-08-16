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
import type { PositionOut } from '@/features/references/api'
import { formatApiError, isApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useUpdatePosition } from './use-position-mutations'

interface Props {
  pos: PositionOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function PositionEditDialog({ pos, open, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const update = useUpdatePosition()
  const m = messages.references

  useEffect(() => {
    if (open && pos) {
      setCode(pos.code)
      setName(pos.name)
      setIsActive(pos.is_active)
      setErrors({})
    }
  }, [open, pos])

  if (!pos) return null

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await update.mutateAsync({
        id: pos.id,
        payload: { code: code.trim(), name: name.trim(), is_active: isActive },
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
            <span className="font-mono text-xs text-muted-foreground">{pos.code}</span> · {pos.name}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="pos-code">{m.positions.forms.code}</Label>
            <Input
              id="pos-code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              aria-invalid={errors.code ? true : undefined}
            />
            {errors.code ? <p className="text-xs text-destructive">{errors.code}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="pos-name">{m.positions.forms.name}</Label>
            <Input
              id="pos-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              aria-invalid={errors.name ? true : undefined}
            />
            {errors.name ? <p className="text-xs text-destructive">{errors.name}</p> : null}
          </div>
          <IsActiveSwitchField id="pos-active" value={isActive} onChange={setIsActive} />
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
