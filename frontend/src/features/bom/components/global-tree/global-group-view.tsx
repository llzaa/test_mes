import type { NomenclatureGroupOut } from '@/lib/api/generated/types.ts/nomenclatureGroupOut'
import { messages } from '@/lib/i18n/messages'

interface Props {
  group: NomenclatureGroupOut
}

/**
 * Read-only view for a NomenclatureGroup row in the global inspector.
 * Shows code, name, scope (project / global), and parent reference.
 */
export function GlobalGroupView({ group }: Props) {
  return (
    <dl className="space-y-3 text-sm">
      <Field label={messages.bom.forms.fields.code} value={group.code} mono />
      <Field label={messages.bom.forms.fields.name} value={group.name} />
      <Field
        label="Область"
        value={group.project_id == null ? 'Глобальна' : `Проєкт #${group.project_id}`}
      />
      <Field
        label="Батьківська папка"
        value={group.parent_id == null ? '—' : `#${group.parent_id}`}
        mono={group.parent_id != null}
      />
      <Field label={messages.bom.forms.fields.active} value={group.is_active ? 'так' : 'ні'} />
    </dl>
  )
}

function Field({
  label,
  value,
  mono = false,
}: {
  label: string
  value: string
  mono?: boolean
}) {
  return (
    <div className="grid grid-cols-[120px_1fr] gap-2 border-b border-border/40 pb-2 last:border-b-0">
      <dt className="text-xs uppercase tracking-wider text-muted-foreground">{label}</dt>
      <dd className={mono ? 'font-mono text-xs' : 'text-foreground'}>{value}</dd>
    </div>
  )
}
