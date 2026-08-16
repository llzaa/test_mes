interface ProjectInlineProps {
  id: string | null | undefined
  name?: string | null
}

export function ProjectInline({ id, name }: ProjectInlineProps) {
  if (!id) {
    return (
      <span className="whitespace-nowrap font-sans text-xs italic text-text-muted">
        Без проєкту
      </span>
    )
  }
  return (
    <span className="inline-flex max-w-full items-baseline gap-1.5 overflow-hidden whitespace-nowrap">
      <span className="shrink-0 whitespace-nowrap font-mono text-xs font-semibold tracking-[0.02em] text-accent">
        {id}
      </span>
      {name && (
        <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap text-xs text-text-secondary">
          {name}
        </span>
      )}
    </span>
  )
}

interface WoInlineProps {
  code: string
}

export function WoInline({ code }: WoInlineProps) {
  return <span className="font-mono text-xs font-medium text-text-primary">{code}</span>
}

export function WoNullInline() {
  return <span className="font-sans text-[11px] italic text-text-muted">—</span>
}
