import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { StatusPill } from '@/components/ui/status-pill'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { formatApiError } from '@/lib/api/error'
import { formatDateOnly } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import {
  useDeleteGoodsReceipt,
  usePostGoodsReceipt,
  useUnpostGoodsReceipt,
} from '../mutations/use-goods-receipt-mutations'
import { goodsReceiptDetailQuery } from '../queries/goods-receipt-queries'

interface Props {
  goodsReceiptId: number
}

export function GoodsReceiptDetailPage({ goodsReceiptId }: Props) {
  const isAdmin = useIsAdmin()
  const navigate = useNavigate()
  const { data: gr } = useSuspenseQuery(goodsReceiptDetailQuery(goodsReceiptId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const project = projects.find((p) => p.id === gr.project_id)

  const postMut = usePostGoodsReceipt()
  const unpostMut = useUnpostGoodsReceipt()
  const deleteMut = useDeleteGoodsReceipt()

  const [postOpen, setPostOpen] = useState(false)
  const [unpostOpen, setUnpostOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  const m = messages.goodsReceipts
  const isDraft = gr.status === 'draft'
  const isPosted = gr.status === 'posted'

  const handlePost = async () => {
    try {
      await postMut.mutateAsync(gr.id)
      toast.success(m.toasts.posted)
      setPostOpen(false)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const handleUnpost = async () => {
    try {
      await unpostMut.mutateAsync(gr.id)
      toast.success(m.toasts.unposted)
      setUnpostOpen(false)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const handleDelete = async () => {
    try {
      await deleteMut.mutateAsync(gr.id)
      toast.success(m.toasts.deleted)
      setDeleteOpen(false)
      navigate({ to: '/goods-receipts/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  return (
    <>
      <div className="mx-auto max-w-[1280px] space-y-6">
        <div>
          <Button asChild variant="ghost" size="sm" className="mb-2 -ml-2">
            <Link to="/goods-receipts/">
              <ArrowLeft size={14} />
              {m.backToList}
            </Link>
          </Button>
          <header className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-3">
                <h1 className="font-mono text-2xl font-bold tracking-tight">{gr.number}</h1>
                <StatusPill tone={isPosted ? 'accent' : 'neutral'}>
                  {isPosted ? m.statusFilters.posted : m.statusFilters.draft}
                </StatusPill>
              </div>
              <div className="mt-1 text-sm text-muted-foreground">
                {project?.name ?? `#${gr.project_id}`} · {formatDateOnly(new Date(gr.receipt_date))}
              </div>
            </div>
            {isAdmin && (
              <div className="flex flex-wrap items-center gap-2">
                {isDraft && (
                  <>
                    <Button type="button" onClick={() => setPostOpen(true)}>
                      {m.actions.post}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => setDeleteOpen(true)}
                      aria-label={m.actions.delete}
                      className="text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 size={14} />
                    </Button>
                  </>
                )}
                {isPosted && (
                  <Button type="button" variant="ghost" onClick={() => setUnpostOpen(true)}>
                    {m.actions.unpost}
                  </Button>
                )}
              </div>
            )}
          </header>
        </div>

        {gr.notes ? (
          <div className="rounded-md border border-border bg-card p-3 text-sm text-muted-foreground">
            {gr.notes}
          </div>
        ) : null}

        <section className="overflow-hidden rounded-lg border border-border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-[48px]">№</TableHead>
                <TableHead>{m.lines.target}</TableHead>
                <TableHead className="text-right">{m.lines.qty}</TableHead>
                <TableHead className="text-right">{m.lines.lengthMm}</TableHead>
                <TableHead>{m.lines.remnant}</TableHead>
                <TableHead>{m.lines.notes}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {gr.lines.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} className="text-center text-muted-foreground py-10">
                    {m.lines.empty}
                  </TableCell>
                </TableRow>
              ) : (
                gr.lines.map((ln, idx) => (
                  <TableRow key={ln.id}>
                    <TableCell className="text-muted-foreground tabular-nums">{idx + 1}</TableCell>
                    <TableCell className="text-sm">{renderTarget(ln)}</TableCell>
                    <TableCell className="text-right tabular-nums">{ln.qty}</TableCell>
                    <TableCell className="text-right tabular-nums">{ln.length_mm ?? '—'}</TableCell>
                    <TableCell>{ln.is_remnant ? m.lines.remnantYes : '—'}</TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {ln.notes || '—'}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </section>
      </div>

      <ConfirmDialog
        open={postOpen}
        onOpenChange={setPostOpen}
        title={m.confirm.postTitle}
        description={m.confirm.postDescription}
        confirmLabel={m.actions.post}
        onConfirm={handlePost}
        isPending={postMut.isPending}
      />
      <ConfirmDialog
        open={unpostOpen}
        onOpenChange={setUnpostOpen}
        title={m.confirm.unpostTitle}
        description={m.confirm.unpostDescription}
        confirmLabel={m.actions.unpost}
        onConfirm={handleUnpost}
        isPending={unpostMut.isPending}
        variant="destructive"
      />
      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title={m.confirm.deleteTitle}
        description={m.confirm.deleteDescription}
        confirmLabel={m.actions.delete}
        onConfirm={handleDelete}
        isPending={deleteMut.isPending}
        variant="destructive"
      />
    </>
  )
}

function renderTarget(ln: {
  material_id: number | null
  part_id: number | null
  assembly_id: number | null
}): string {
  if (ln.material_id !== null) return `${messages.goodsReceipts.lines.material} #${ln.material_id}`
  if (ln.part_id !== null) return `${messages.goodsReceipts.lines.part} #${ln.part_id}`
  if (ln.assembly_id !== null) return `${messages.goodsReceipts.lines.assembly} #${ln.assembly_id}`
  return '—'
}
