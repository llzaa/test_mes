import { requireAuth } from '@/features/auth/guards/require-auth'
import { BomImportPage } from '@/features/bom-import/pages/bom-import-page'
import { messages } from '@/lib/i18n/messages'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/projects/import')({
  beforeLoad: requireAuth,
  component: BomImportPage,
  staticData: { crumb: messages.crumbs.projectImport },
})
