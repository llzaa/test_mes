import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { NomenclatureGroupOut } from '@/lib/api/generated/types.ts/nomenclatureGroupOut'
import { messages } from '@/lib/i18n/messages'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { useUpdateGroupGlobal } from '../../queries/global-mutations'
import { FormField } from '../inspector/form-field'

interface Props {
  initialValues: NomenclatureGroupOut
  onSaved: () => void
  onCancel: () => void
}

/**
 * Minimal NomenclatureGroup edit form for the global page inspector.
 * Only `code` + `name` are editable here; folder reparenting is via DnD on
 * the tree, soft-deletion via the dedicated delete action.
 */
export function GlobalGroupForm({ initialValues, onSaved, onCancel }: Props) {
  const [code, setCode] = useState(initialValues.code)
  const [name, setName] = useState(initialValues.name)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const updateMut = useUpdateGroupGlobal()

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = name.trim()
    if (!trimmed) {
      setErrors({ name: messages.bom.forms.common.required })
      return
    }
    try {
      await updateMut.mutateAsync({
        groupId: initialValues.id,
        payload: { code: code.trim(), name: trimmed },
      })
      toast.success(messages.bom.forms.common.saved)
      onSaved()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : messages.bom.forms.common.saveError)
    }
  }

  return (
    <form className="space-y-4" onSubmit={onSubmit} noValidate>
      <FormField label={messages.bom.forms.fields.code} htmlFor="grp-code">
        <Input id="grp-code" value={code} onChange={(e) => setCode(e.target.value)} />
      </FormField>
      <FormField
        label={messages.bom.forms.fields.name}
        htmlFor="grp-name"
        required
        error={errors.name}
      >
        <Input
          id="grp-name"
          value={name}
          onChange={(e) => {
            setName(e.target.value)
            setErrors({})
          }}
          autoFocus
        />
      </FormField>
      <div className="flex justify-end gap-2 border-t border-border pt-4">
        <Button type="button" variant="outline" onClick={onCancel} disabled={updateMut.isPending}>
          {messages.common.cancel}
        </Button>
        <Button type="submit" disabled={updateMut.isPending}>
          {updateMut.isPending ? (
            <>
              <Loader2 className="mr-1 size-4 animate-spin" />
              {messages.bom.forms.common.savePending}
            </>
          ) : (
            messages.bom.forms.common.save
          )}
        </Button>
      </div>
    </form>
  )
}
