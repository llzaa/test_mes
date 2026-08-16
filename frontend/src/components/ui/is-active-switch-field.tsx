import { Label } from '@/components/ui/label'
import { StatusPill } from '@/components/ui/status-pill'
import { Switch } from '@/components/ui/switch'
import { messages } from '@/lib/i18n/messages'

interface Props {
  /** Used for label/htmlFor + Switch id — must be unique per form. */
  id: string
  value: boolean
  onChange: (value: boolean) => void
  disabled?: boolean
}

/**
 * Unified `is_active` toggle for any edit form. Renders as a card-bordered
 * row: label + dynamic hint on the left, live StatusPill (lime/neutral) +
 * Switch on the right.
 *
 * Used by the project edit dialog and the BOM inspector forms
 * (Material / Part / Assembly) so a single visual idiom signals
 * active-vs-archived across the app. All copy lives under
 * `messages.common.status*`.
 */
export function IsActiveSwitchField({ id, value, onChange, disabled }: Props) {
  const c = messages.common
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card/40 px-3 py-2.5">
      <div className="flex min-w-0 flex-col gap-0.5">
        <Label htmlFor={id} className="cursor-pointer text-sm">
          {c.statusFieldLabel}
        </Label>
        <span className="truncate text-xs text-muted-foreground">
          {value ? c.statusActiveHint : c.statusArchivedHint}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <StatusPill tone={value ? 'accent' : 'neutral'}>
          {value ? c.statusActive : c.statusArchived}
        </StatusPill>
        <Switch id={id} checked={value} onCheckedChange={onChange} disabled={disabled} />
      </div>
    </div>
  )
}
