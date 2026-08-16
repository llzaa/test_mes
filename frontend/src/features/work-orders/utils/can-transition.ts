import type { WoStatus } from '@/features/work-orders/types'

/**
 * State-machine predicates для двостанної моделі (ADR-0004).
 *
 * | status | post | unpost | delete |
 * |--------|:----:|:------:|:------:|
 * | draft  |  ✓   |        |   ✓*   |
 * | posted |      |   ✓    |        |
 *
 *  * delete блокується runtime-preflight-ом якщо є subordinate documents.
 */
export const canPost = (status: WoStatus): boolean => status === 'draft'
export const canUnpost = (status: WoStatus): boolean => status === 'posted'
export const canDelete = (status: WoStatus): boolean => status === 'draft'
