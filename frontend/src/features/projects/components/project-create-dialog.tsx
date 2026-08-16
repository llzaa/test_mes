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
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useCreateProject } from '../hooks/use-project-mutations'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function ProjectCreateDialog({ open, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [customer, setCustomer] = useState('')
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useCreateProject()

  useEffect(() => {
    if (open) {
      setCode('')
      setName('')
      setCustomer('')
      setNotes('')
      setErrors({})
    }
  }, [open])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedCode = code.trim()
    const trimmedName = name.trim()
    const fieldErrors: Record<string, string> = {}
    if (!trimmedCode) fieldErrors.code = messages.projects.forms.validation.codeRequired
    if (!trimmedName) fieldErrors.name = messages.projects.forms.validation.nameRequired
    if (Object.keys(fieldErrors).length > 0) {
      setErrors(fieldErrors)
      return
    }
    try {
      await create.mutateAsync({
        code: trimmedCode,
        name: trimmedName,
        customer_name: customer.trim(),
        notes: notes.trim(),
      })
      toast.success(messages.projects.forms.toasts.created)
      onOpenChange(false)
    } catch (err) {
      if (isApiError(err) && err.errors.code?.[0]) {
        setErrors({ code: err.errors.code[0] })
        return
      }
      toast.error(formatApiError(err))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{messages.projects.forms.createTitle}</DialogTitle>
          <DialogDescription>{messages.projects.forms.createDescription}</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="proj-code">{messages.projects.forms.fields.code}</Label>
            <Input
              id="proj-code"
              autoComplete="off"
              autoFocus
              value={code}
              onChange={(e) => {
                setCode(e.target.value)
                if (errors.code) setErrors((prev) => ({ ...prev, code: '' }))
              }}
              aria-invalid={errors.code ? true : undefined}
            />
            {errors.code ? <p className="text-xs text-destructive">{errors.code}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="proj-name">{messages.projects.forms.fields.name}</Label>
            <Input
              id="proj-name"
              autoComplete="off"
              value={name}
              onChange={(e) => {
                setName(e.target.value)
                if (errors.name) setErrors((prev) => ({ ...prev, name: '' }))
              }}
              aria-invalid={errors.name ? true : undefined}
            />
            {errors.name ? <p className="text-xs text-destructive">{errors.name}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="proj-customer">{messages.projects.forms.fields.customer}</Label>
            <Input
              id="proj-customer"
              autoComplete="off"
              value={customer}
              onChange={(e) => setCustomer(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="proj-notes">{messages.projects.forms.fields.notes}</Label>
            <Input
              id="proj-notes"
              autoComplete="off"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={create.isPending}
            >
              {messages.common.cancel}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? messages.common.loading : messages.common.create}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
