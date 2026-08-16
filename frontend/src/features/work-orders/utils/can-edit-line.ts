/**
 * State-machine utilities for line editability (ADR-0004 — two-state).
 *
 * У двостанній моделі `draft ⇄ posted` planned-цифри живуть у WO,
 * а актуальні рухи матеріалів — у subordinate documents (MIN/PR/GR).
 * Раніше (4-state) `actual_quantity` був редагованим у `issued` для
 * запису deviations від плану; з ADR-0004 цей шлях зник — деривація
 * фактичних обсягів цілком в руках subordinate-документів. Якщо
 * проведений документ потрібно поправити — виконуй `unpost` (повертає
 * WO у `draft`) і відредагуй subordinate flow.
 *
 *  - **planned** quantity → editable ONLY у `draft`.
 *  - **actual** quantity → НЕ редагується через WO (rely on MIN/PR/GR).
 *  - notes / textual fields → editable ONLY у `draft` (`posted` — frozen).
 */
import type { WoStatus } from '@/features/work-orders/types'

/** Plan qty: editable ONLY in draft state. */
export function canEditPlannedQty(status: WoStatus): boolean {
  return status === 'draft'
}

/**
 * Actual qty: системно (re-)derived з subordinate-документів (ADR-0004).
 * Параметр `_status` лишається для сумісності із сигнатурою інших
 * `canEdit*` предикатів і майбутньою регресією — якщо випадково
 * відкриєш inline-write знову, тип одразу зловить помилку.
 */
export function canEditActualQty(_status: WoStatus): boolean {
  return false
}

/** Notes / text fields: editable ONLY in draft. */
export function canEditNotes(status: WoStatus): boolean {
  return status === 'draft'
}
