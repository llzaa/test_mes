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

import { useCreateOperation } from './use-operation-mutations'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function OperationCreateDialog({ open, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useCreateOperation()
  const m = messages.references

  useEffect(() => {
    if (open) {
      setCode('')
      setName('')
      setErrors({})
    }
  }, [open])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const f: Record<string, string> = {}
    if (!code.trim()) f.code = messages.common.required
    if (!name.trim()) f.name = messages.common.required
    if (Object.keys(f).length > 0) {
      setErrors(f)
      return
    }
    try {
      await create.mutateAsync({
        code: code.trim(),
        name: name.trim(),
        work_order_types: ['cutter'],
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
          <DialogTitle>{m.operations.title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="op-code">{m.operations.forms.code}</Label>
            <Input
              id="op-code"
              autoFocus
              value={code}
              onChange={(e) => {
                setCode(e.target.value)
                if (errors.code) setErrors((p) => ({ ...p, code: '' }))
              }}
              aria-invalid={errors.code ? true : undefined}
            />
            {errors.code ? <p className="text-xs text-destructive">{errors.code}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="op-name">{m.operations.forms.name}</Label>
            <Input
              id="op-name"
              value={name}
              onChange={(e) => {
                setName(e.target.value)
                if (errors.name) setErrors((p) => ({ ...p, name: '' }))
              }}
              aria-invalid={errors.name ? true : undefined}
            />
            {errors.name ? <p className="text-xs text-destructive">{errors.name}</p> : null}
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
