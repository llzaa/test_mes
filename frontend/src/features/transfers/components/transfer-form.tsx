import { DocField } from '@/components/documents'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { TransferWarehouseSelect } from './transfer-warehouse-select'

export interface TransferFormHeaderValues {
  source_warehouse_id: number | null
  destination_warehouse_id: number | null
  target_project_id: number | null
  transfer_date: string
  notes: string
}

interface TransferFormProps {
  values: TransferFormHeaderValues
  onChange: (next: Partial<TransferFormHeaderValues>) => void
  disabled?: boolean
}

const NULL_PROJECT = '__null__'

/**
 * Header form for Transfer document — source/destination warehouse, target
 * project (ownership re-stamp), date, notes.
 *
 * Після ADR-0006 склад — чиста локація: той самий склад джерела й призначення
 * валідний (перештамп проекту без фізичного руху). Backend на post відхиляє
 * лише повний no-op, тож клієнт не блокує однаковий склад.
 *
 * `target_project_id` перепризначає власність матеріалу; «Без проєкту» (null) —
 * нічийний матеріал.
 */
export function TransferForm({ values, onChange, disabled }: TransferFormProps) {
  const t = messages.transfers
  const { data: projects } = useSuspenseQuery(projectsListQuery())

  return (
    <div className="grid grid-cols-2 gap-3 p-3.5">
      <DocField label={t.fields.sourceWarehouse} required hint={t.fields.sourceWarehouseHint}>
        <TransferWarehouseSelect
          id="transfer-source-warehouse"
          value={values.source_warehouse_id}
          onChange={(v) => onChange({ source_warehouse_id: v })}
          excludeId={values.destination_warehouse_id}
          placeholder={t.fields.sourceWarehousePlaceholder}
          disabled={disabled}
        />
      </DocField>
      <DocField
        label={t.fields.destinationWarehouse}
        required
        hint={t.fields.destinationWarehouseHint}
      >
        <TransferWarehouseSelect
          id="transfer-destination-warehouse"
          value={values.destination_warehouse_id}
          onChange={(v) => onChange({ destination_warehouse_id: v })}
          excludeId={values.source_warehouse_id}
          placeholder={t.fields.destinationWarehousePlaceholder}
          disabled={disabled}
        />
      </DocField>
      <DocField label={t.fields.targetProject} hint={t.fields.targetProjectHint}>
        <Select
          value={values.target_project_id != null ? String(values.target_project_id) : NULL_PROJECT}
          onValueChange={(v) =>
            onChange({ target_project_id: v === NULL_PROJECT ? null : Number(v) })
          }
          disabled={disabled}
        >
          <SelectTrigger id="transfer-target-project" size="sm" className="w-full">
            <SelectValue placeholder={t.fields.targetProjectPlaceholder} />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NULL_PROJECT}>
              <span className="text-xs italic text-text-muted">
                {t.fields.targetProjectPlaceholder}
              </span>
            </SelectItem>
            {projects.map((p) => (
              <SelectItem key={p.id} value={String(p.id)}>
                <span className="inline-flex items-baseline gap-2">
                  <span className="font-mono text-xs font-semibold text-accent">{p.code}</span>
                  <span className="text-xs text-text-secondary">{p.name}</span>
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </DocField>
      <DocField label={t.fields.transferDate} required>
        <DateField
          value={values.transfer_date}
          onCommit={(v) => onChange({ transfer_date: v })}
          disabled={disabled}
        />
      </DocField>
      <DocField label={t.fields.notes}>
        <TextField
          value={values.notes}
          onCommit={(v) => onChange({ notes: v })}
          disabled={disabled}
          placeholder="Опціонально"
        />
      </DocField>
    </div>
  )
}

function TextField({
  value,
  onCommit,
  placeholder,
  disabled,
}: {
  value: string
  onCommit: (next: string) => void
  placeholder?: string
  disabled?: boolean
}) {
  const [local, setLocal] = useState(value)
  return (
    <Input
      id="transfer-notes"
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      onBlur={() => {
        if (local !== value) onCommit(local)
      }}
      placeholder={placeholder}
      disabled={disabled}
    />
  )
}

function DateField({
  value,
  onCommit,
  disabled,
}: {
  value: string
  onCommit: (next: string) => void
  disabled?: boolean
}) {
  const [local, setLocal] = useState(value)
  return (
    <Input
      id="transfer-date"
      type="date"
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      onBlur={() => {
        if (local !== value) onCommit(local)
      }}
      disabled={disabled}
    />
  )
}
