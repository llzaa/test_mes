import { formatApiError } from '@/lib/api/error'
import { useNavigate } from '@tanstack/react-router'
import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import { useCreateEmptyTransfer } from '../mutations/use-transfer-mutations'

/**
 * Створення переміщення (ADR-0006 UX): одноекранний flow, як MIN/GR.
 *
 * Більше немає окремої форми-шапки. Ця сторінка лише створює порожній DRAFT
 * (`POST /api/transfers/drafts/`) і одразу перенаправляє у детальний редактор,
 * де заповнюються склади/проєкт/рядки і документ проводиться. Залишена для
 * сумісності з прямою навігацією на `/transfers/new`; основний шлях —
 * кнопка «створити» у списку.
 */
export function TransferCreatePage() {
  const navigate = useNavigate()
  const createEmpty = useCreateEmptyTransfer()
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true
    void (async () => {
      try {
        const created = await createEmpty.mutateAsync()
        navigate({
          to: '/transfers/$transferId',
          params: { transferId: String(created.id) },
          replace: true,
        } as unknown as Parameters<typeof navigate>[0])
      } catch (err) {
        toast.error(formatApiError(err))
        navigate({ to: '/transfers/' } as unknown as Parameters<typeof navigate>[0])
      }
    })()
  }, [createEmpty, navigate])

  return (
    <>
      <div className="mx-auto max-w-[900px] p-6 text-sm text-text-secondary">
        Створення переміщення…
      </div>
    </>
  )
}
