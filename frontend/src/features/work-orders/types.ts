/**
 * Narrowed enum types for the work-orders feature.
 *
 * Backend contract types `WorkOrderOut.status` and `WorkOrderOut.work_order_type`
 * are loose `string`. We narrow at the consumer boundary (badges/pills) and
 * keep the network types untouched.
 *
 * ADR-0004: two-state lifecycle — `draft ⇄ posted`. `issued` / `cancelled`
 * legacy values are gone; `WoStatusBadge` keeps defensive label fallbacks
 * for backend enum drift.
 */

export type WoStatus = 'draft' | 'posted'
export type WoType = 'cutter' | 'welder'

export const WO_STATUSES: readonly WoStatus[] = ['draft', 'posted']
export const WO_TYPES: readonly WoType[] = ['cutter', 'welder']
