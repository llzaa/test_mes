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
import { IsActiveSwitchField } from '@/components/ui/is-active-switch-field'
import { Label } from '@/components/ui/label'
import { formatApiError } from '@/lib/api/error'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import type { ProjectUpdate } from '@/lib/api/generated/types.ts/projectUpdate'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useUpdateProject } from '../hooks/use-project-mutations'

interface Props {
  open: boolean
  project: ProjectSchema | null
  onOpenChange: (open: boolean) => void
}

/**
 * PATCH semantics — only the changed fields go on the wire. Untouched fields
 * are omitted from the payload so the backend's `exclude_unset=True` skips
 * them. This keeps the audit trail (`HistoricalRecords`) tight.
 */
export function ProjectEditDialog({ open, project, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [customer, setCustomer] = useState('')
  const [notes, setNotes] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const update = useUpdateProject()

  useEffect(() => {
    if (open && project) {
      setCode(project.code)
      setName(project.name)
      setCustomer(project.customer_name)
      setNotes(project.notes)
      setIsActive(project.is_active)
      setErrors({})
    }
  }, [open, project])

  if (!project) return null

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedCode = code.trim()
    const trimmedName = name.trim()
    const fieldErrors: Record<string, string> = {}
    if (!trimmedCode) fieldErrors.code = messages.common.required
    if (!trimmedName) fieldErrors.name = messages.projects.forms.validation.nameRequired
    if (Object.keys(fieldErrors).length > 0) {
      setErrors(fieldErrors)
      return
    }
    const payload: ProjectUpdate = {}
    if (trimmedCode !== project.code) payload.code = trimmedCode
    if (trimmedName !== project.name) payload.name = trimmedName
    if (customer.trim() !== project.customer_name) payload.customer_name = customer.trim()
    if (notes.trim() !== project.notes) payload.notes = notes.trim()
    if (isActive !== project.is_active) payload.is_active = isActive
    if (Object.keys(payload).length === 0) {
      onOpenChange(false)
      return
    }
    try {
      await update.mutateAsync({ projectId: project.id, payload })
      toast.success(messages.projects.forms.toasts.updated)
      onOpenChange(false)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{messages.projects.forms.editTitle}</DialogTitle>
          <DialogDescription>{messages.projects.forms.editDescription}</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="proj-edit-code">{messages.projects.forms.fields.code}</Label>
            <Input
              id="proj-edit-code"
              autoComplete="off"
              value={code}
              onChange={(e) => {
                setCode(e.target.value)
                if (errors.code) setErrors((prev) => ({ ...prev, code: '' }))
              }}
              aria-invalid={errors.code ? true : undefined}
              className="font-mono tabular-nums"
            />
            {errors.code ? <p className="text-xs text-destructive">{errors.code}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="proj-edit-name">{messages.projects.forms.fields.name}</Label>
            <Input
              id="proj-edit-name"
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
            <Label htmlFor="proj-edit-customer">{messages.projects.forms.fields.customer}</Label>
            <Input
              id="proj-edit-customer"
              autoComplete="off"
              value={customer}
              onChange={(e) => setCustomer(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="proj-edit-notes">{messages.projects.forms.fields.notes}</Label>
            <Input
              id="proj-edit-notes"
              autoComplete="off"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
          <IsActiveSwitchField id="proj-edit-active" value={isActive} onChange={setIsActive} />
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={update.isPending}
            >
              {messages.common.cancel}
            </Button>
            <Button type="submit" disabled={update.isPending}>
              {update.isPending ? messages.common.loading : messages.common.save}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
