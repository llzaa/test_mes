import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Scissors, Zap } from 'lucide-react'

interface WoTypePillProps {
  /** Loose backend `work_order_type` ('cutter' | 'welder'). */
  type: string
}

/**
 * Compact pill for work-order type. Cutter — нейтральний (ножиці), welder —
 * lime-акцент (іскра), щоб у змішаному списку типи читалися миттєво.
 */
export function WoTypePill({ type }: WoTypePillProps) {
  const isWelder = type === 'welder'
  const Icon = isWelder ? Zap : Scissors
  const label = isWelder ? messages.woType.welder : messages.woType.cutter
  return (
    <span
      data-slot="wo-type-pill"
      data-wo-type={type}
      className={cn(
        'inline-flex items-center gap-1.5 rounded-[3px] border px-1.5 py-0.5 font-mono text-2xs font-semibold uppercase tracking-[0.06em] leading-[1.5]',
        isWelder
          ? 'border-accent/30 bg-accent/10 text-accent'
          : 'border-border bg-card text-muted-foreground',
      )}
    >
      <Icon
        size={11}
        className={isWelder ? 'text-accent/80' : 'text-muted-foreground/70'}
        strokeWidth={1.6}
      />
      {label}
    </span>
  )
}
