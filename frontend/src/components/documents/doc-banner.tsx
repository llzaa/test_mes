import type { LucideIcon } from 'lucide-react'

export type DocBannerKind = 'info' | 'success' | 'warn' | 'error'

const KIND_STYLES: Record<DocBannerKind, string> = {
  info: 'bg-bg-card border-border text-text-secondary',
  success: 'bg-status-posted-bg border-status-posted/30 text-accent',
  warn: 'bg-status-issued-bg border-status-issued/30 text-status-issued',
  error: 'bg-status-cancelled-bg border-status-cancelled/30 text-status-cancelled',
}

interface DocBannerProps {
  kind: DocBannerKind
  icon: LucideIcon
  message: string
}

export function DocBanner({ kind, icon: Icon, message }: DocBannerProps) {
  return (
    <div
      className={`flex items-center gap-2.5 rounded-md border px-3.5 py-2.5 text-xs ${KIND_STYLES[kind]}`}
      data-slot="doc-banner"
      data-kind={kind}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" />
      <span className="flex-1">{message}</span>
    </div>
  )
}
