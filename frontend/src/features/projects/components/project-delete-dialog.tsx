import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { formatApiError } from '@/lib/api/error'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { messages } from '@/lib/i18n/messages'
import { toast } from 'sonner'

import { useDeleteProject } from '../hooks/use-project-mutations'

interface Props {
  open: boolean
  project: ProjectSchema | null
  onOpenChange: (open: boolean) => void
}

export function ProjectDeleteDialog({ open, project, onOpenChange }: Props) {
  const del = useDeleteProject()
  if (!project) return null

  const onConfirm = async () => {
    try {
      await del.mutateAsync(project.id)
      toast.success(messages.projects.forms.toasts.deleted)
      onOpenChange(false)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  return (
    <ConfirmDialog
      open={open}
      onOpenChange={onOpenChange}
      title={messages.projects.forms.deleteTitle}
      description={
        <p className="text-sm text-muted-foreground">
          <span className="font-mono text-xs">{project.code}</span> · {project.name}
          <br />
          {messages.projects.forms.deleteDescription}
        </p>
      }
      variant="destructive"
      confirmLabel={messages.projects.buttons.delete}
      isPending={del.isPending}
      onConfirm={onConfirm}
    />
  )
}
