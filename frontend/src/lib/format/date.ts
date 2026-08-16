import { format } from 'date-fns'
import { toZonedTime } from 'date-fns-tz'
import { uk } from 'date-fns/locale'

const DEFAULT_TZ = 'Europe/Kyiv'

function adjustToTz(date: Date, tz: string): Date {
  return toZonedTime(date, tz)
}

export function formatDate(date: Date, tz: string = DEFAULT_TZ): string {
  return format(adjustToTz(date, tz), 'dd.MM.yyyy HH:mm', { locale: uk })
}

export function formatDateOnly(date: Date, tz: string = DEFAULT_TZ): string {
  return format(adjustToTz(date, tz), 'dd.MM.yyyy', { locale: uk })
}

export function formatTimeOnly(date: Date, tz: string = DEFAULT_TZ): string {
  return format(adjustToTz(date, tz), 'HH:mm', { locale: uk })
}
