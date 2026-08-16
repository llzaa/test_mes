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
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useCreateGroupGlobal } from '../../queries/global-mutations'
import { ProjectPicker } from '../pickers/project-picker'

export interface FolderCreateContext {
  parentId: number | null
  /** When set, the dialog scopes the folder to this project; null = global. */
  projectId: number | null
  /** When true, the dialog renders a ProjectPicker so the user can choose
   *  the scope for a brand-new top-level folder. */
  allowProjectPick?: boolean
}

interface Props {
  open: boolean
  context: FolderCreateContext | null
  onOpenChange: (open: boolean) => void
}

/**
 * Modal for creating a new NomenclatureGroup. Used by:
 *   - the toolbar "+ Папка" action (allowProjectPick=true; user picks scope);
 *   - the folder kebab "+ Підпапка" action (parentId + projectId from row).
 *
 * The form is intentionally minimal — just code (optional) + name. Everything
 * else (parent, project) is implied by the trigger context. Reparenting is
 * via DnD on the tree.
 */
export function FolderCreateDialog({ open, context, onOpenChange }: Props) {
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [projectId, setProjectId] = useState<number | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const create = useCreateGroupGlobal()

  useEffect(() => {
    if (open) {
      setCode('')
      setName('')
      setProjectId(context?.projectId ?? null)
      setErrors({})
    }
  }, [open, context])

  if (!context) return null

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmedName = name.trim()
    if (!trimmedName) {
      setErrors({ name: messages.bom.forms.common.required })
      return
    }
    try {
      await create.mutateAsync({
        project_id: context.allowProjectPick ? projectId : context.projectId,
        parent_id: context.parentId,
        code: code.trim(),
        name: trimmedName,
      })
      toast.success(messages.bom.forms.common.created)
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : messages.bom.forms.common.saveError)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{context.parentId ? 'Створити підпапку' : 'Створити папку'}</DialogTitle>
          <DialogDescription>
            {context.parentId
              ? 'Папка буде створена всередині поточної.'
              : context.allowProjectPick
                ? 'Виберіть проєкт або залиште поле порожнім — папка буде глобальною.'
                : 'Папка буде створена в обраній області.'}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          {context.allowProjectPick && (
            <div className="space-y-2">
              <Label htmlFor="folder-project">Проєкт (опціонально)</Label>
              <ProjectPicker
                id="folder-project"
                value={projectId}
                onChange={setProjectId}
                placeholder="Без проєкту (глобальна папка)"
              />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="folder-code">{messages.bom.forms.fields.code}</Label>
            <Input
              id="folder-code"
              autoComplete="off"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder={messages.bom.forms.common.codeAuto}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="folder-name">{messages.bom.forms.fields.name}</Label>
            <Input
              id="folder-name"
              autoComplete="off"
              autoFocus
              value={name}
              onChange={(e) => {
                setName(e.target.value)
                setErrors({})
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
              {messages.common.cancel}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? messages.bom.forms.common.savePending : messages.common.create}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
