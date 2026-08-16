import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatApiError, isApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useCreateUnit } from './use-unit-mutations'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UnitCreateDialog({ open, onOpenChange }: Props) {
  const [name, setName] = useState('')
  const [shortName, setShortName] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useCreateUnit()
  const m = messages.references

  useEffect(() => {
    if (open) {
      setName('')
      setShortName('')
      setErrors({})
    }
  }, [open])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedName = name.trim()
    if (!trimmedName) {
      setErrors({ name: messages.common.required })
      return
    }
    try {
      await create.mutateAsync({ name: trimmedName, short_name: shortName.trim() })
      toast.success(m.common.created)
      onOpenChange(false)
    } catch (err) {
      if (isApiError(err)) {
        const fieldErrors: Record<string, string> = {}
        for (const [field, msgs] of Object.entries(err.errors)) {
          if (msgs?.[0]) fieldErrors[field] = msgs[0]
        }
        if (Object.keys(fieldErrors).length > 0) {
          setErrors(fieldErrors)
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
          <DialogTitle>{m.units.title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="unit-name">{m.units.forms.name}</Label>
            <Input
              id="unit-name"
              autoComplete="off"
              autoFocus
              value={name}
              onChange={(e) => {
                setName(e.target.value)
                if (errors.name) setErrors((p) => ({ ...p, name: '' }))
              }}
              aria-invalid={errors.name ? true : undefined}
            />
            {errors.name ? <p className="text-xs text-destructive">{errors.name}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="unit-short">{m.units.forms.shortName}</Label>
            <Input
              id="unit-short"
              autoComplete="off"
              value={shortName}
              onChange={(e) => setShortName(e.target.value)}
            />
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
