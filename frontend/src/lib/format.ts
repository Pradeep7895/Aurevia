import { differenceInCalendarDays, format, parseISO } from 'date-fns'

export { formatINR } from '@/lib/utils'

export function toISODate(d: Date): string {
  return format(d, 'yyyy-MM-dd')
}

export function parseDate(s: string): Date {
  return parseISO(s)
}

export function shortDate(s: string): string {
  return format(parseISO(s), 'EEE d MMM')
}

export function longDate(s: string): string {
  return format(parseISO(s), 'EEE, d MMM yyyy')
}

export function dateTime(s: string): string {
  return format(parseISO(s), 'd MMM yyyy, h:mm a')
}

export function nightsBetween(a: string, b: string): number {
  return differenceInCalendarDays(parseISO(b), parseISO(a))
}

export function plural(n: number, word: string, pluralWord = `${word}s`): string {
  return `${n} ${n === 1 ? word : pluralWord}`
}

export const MEAL_LABEL: Record<string, string> = {
  EP: 'Room only',
  CP: 'Breakfast included',
  MAP: 'Breakfast + dinner',
  AP: 'All meals',
}

export const STATUS_LABEL: Record<string, string> = {
  pending_payment: 'Awaiting payment',
  confirmed: 'Confirmed',
  checked_in: 'Checked in',
  checked_out: 'Checked out',
  completed: 'Completed',
  cancelled_by_guest: 'Cancelled',
  cancelled_by_hotel: 'Cancelled by hotel',
  no_show: 'No-show',
  expired: 'Expired',
  failed: 'Failed',
}

export function titleCase(s: string): string {
  return s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
