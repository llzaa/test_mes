/**
 * Storekeeping types — більшість тепер генерується orval-ом.
 * Локально лишається тільки PendingWO (ad-hoc DTO для /storekeeping/pending/).
 */

export type { MaterialIssueCreateIn } from '@/lib/api/generated/types.ts/materialIssueCreateIn'
export type { MaterialIssueLineIn } from '@/lib/api/generated/types.ts/materialIssueLineIn'
export type { MaterialIssueLineOut } from '@/lib/api/generated/types.ts/materialIssueLineOut'
export type { MaterialIssueOut } from '@/lib/api/generated/types.ts/materialIssueOut'

export interface PendingWO {
  work_order_id: number
  work_order_number: string
  project_id: number
  project_name: string
  work_date: string
  lines_count: number
  remaining_qty: number
}
