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

interface Props {
  open: boolean
  /** Display title — uses i18n. */
  sourceCode: string
  targetCode: string
  onConfirm: (quantity: number) => void
  onCancel: () => void
}

/**
 * Mini quantity prompt shown when a Part/Asm is dropped onto an Assembly in
 * the global tree. Confirms the new AssemblyComponent quantity (default 1)
 * before posting.
 */
export function QuantityPromptDialog({ open, sourceCode, targetCode, onConfirm, onCancel }: Props) {
  const [value, setValue] = useState('1')

  useEffect(() => {
    if (open) setValue('1')
  }, [open])

  const n = Number(value)
  const isValid = Number.isInteger(n) && n >= 1

  return (
    <Dialog open={open} onOpenChange={(o) => (o ? null : onCancel())}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{messages.bom.addComponent.modalTitle}</DialogTitle>
          <DialogDescription>
            <span className="font-mono text-xs">{sourceCode}</span> →{' '}
            <span className="font-mono text-xs">{targetCode}</span>
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Label htmlFor="qty-prompt">{messages.bom.addComponent.quantityLabel}</Label>
          <Input
            id="qty-prompt"
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && isValid) {
                e.preventDefault()
                onConfirm(n)
              }
            }}
            autoFocus
          />
          {!isValid && <p className="text-xs text-destructive">Кількість має бути ≥ 1</p>}
        </div>
        <DialogFooter>
          <Button type="button" variant="ghost" onClick={onCancel}>
            {messages.common.cancel}
          </Button>
          <Button type="button" disabled={!isValid} onClick={() => onConfirm(n)}>
            {messages.bom.addComponent.submit}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
