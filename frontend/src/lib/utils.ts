import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatINR(val: number | undefined | null): string {
  if (val === undefined || val === null || Number.isNaN(val)) return '—'
  return `₹${val.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}
