import React from 'react'
import { cn } from '../../lib/utils'

export function Card({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={cn('rounded-lg border border-slate-800 bg-slate-900/90 p-4 dark:border-slate-800 dark:bg-slate-900/90 light:border-slate-200 light:bg-white', className)}>
      {children}
    </div>
  )
}

export function Badge({
  variant = 'neutral',
  children,
}: {
  variant?: 'buy' | 'sell' | 'neutral' | 'blue' | 'warn'
  children: React.ReactNode
}) {
  const styles = {
    buy: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    sell: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
    neutral: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
    blue: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
    warn: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  }[variant]
  return (
    <span className={cn('inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold', styles)}>
      {children}
    </span>
  )
}

export function MetricCard({
  label,
  value,
  sub,
  tone = 'default',
  tooltip,
}: {
  label: string
  value: string
  sub?: string
  tone?: 'default' | 'positive' | 'negative'
  tooltip?: string
}) {
  const toneCls =
    tone === 'positive'
      ? 'text-emerald-400'
      : tone === 'negative'
      ? 'text-rose-400'
      : 'text-slate-100'
  return (
    <Card className="p-3.5" >
      <div className="flex items-center justify-between text-xs text-slate-400" title={tooltip}>
        <span>{label}</span>
      </div>
      <div className={cn('mt-1 text-xl font-semibold tracking-tight', toneCls)}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-400">{sub}</div>}
    </Card>
  )
}
