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
import { formatApiError, isApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import type { UnitOut } from '@/features/references/api'
import { useUpdateUnit } from './use-unit-mutations'

interface Props {
  unit: UnitOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UnitEditDialog({ unit, open, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [shortName, setShortName] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const update = useUpdateUnit()
  const m = messages.references

  useEffect(() => {
    if (open && unit) {
      setCode(unit.code)
      setName(unit.name)
      setShortName(unit.short_name)
      setIsActive(unit.is_active)
      setErrors({})
    }
  }, [open, unit])

  if (!unit) return null

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedCode = code.trim()
    const trimmedName = name.trim()
    const fieldErrors: Record<string, string> = {}
    if (!trimmedCode) fieldErrors.code = messages.common.required
    if (!trimmedName) fieldErrors.name = messages.common.required
    if (Object.keys(fieldErrors).length > 0) {
      setErrors(fieldErrors)
      return
    }
    try {
      await update.mutateAsync({
        id: unit.id,
        payload: {
          code: trimmedCode,
          name: trimmedName,
          short_name: shortName.trim(),
          is_active: isActive,
        },
      })
      toast.success(m.common.saved)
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
          <DialogTitle>
            <span className="font-mono text-xs text-muted-foreground">{unit.code}</span> ·{' '}
            {unit.name}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="unit-code">{m.units.forms.code}</Label>
            <Input
              id="unit-code"
              value={code}
              onChange={(e) => {
                setCode(e.target.value)
                if (errors.code) setErrors((p) => ({ ...p, code: '' }))
              }}
              aria-invalid={errors.code ? true : undefined}
              className="font-mono tabular-nums"
            />
            {errors.code ? <p className="text-xs text-destructive">{errors.code}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="unit-name">{m.units.forms.name}</Label>
            <Input
              id="unit-name"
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
              value={shortName}
              onChange={(e) => setShortName(e.target.value)}
            />
          </div>
          <IsActiveSwitchField id="unit-active" value={isActive} onChange={setIsActive} />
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
