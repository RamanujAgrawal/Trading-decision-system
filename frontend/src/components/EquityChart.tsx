import { useEffect, useRef } from 'react'
import { createChart, ColorType, type Time } from 'lightweight-charts'

export interface EquityPoint {
  date: string
  strategy: number
  nifty50?: number | null
}

export function EquityChart({ data, height = 320 }: { data: EquityPoint[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el || data.length === 0) return

    const chart = createChart(el, {
      layout: { background: { type: ColorType.Solid, color: '#0f172a' }, textColor: '#94a3b8' },
      grid: {
        vertLines: { color: 'rgba(148, 163, 184, 0.08)' },
        horzLines: { color: 'rgba(148, 163, 184, 0.08)' },
      },
      rightPriceScale: { borderColor: '#1e293b' },
      timeScale: { borderColor: '#1e293b' },
      width: el.clientWidth,
      height,
    })

    const stratSeries = chart.addLineSeries({ color: '#10b981', lineWidth: 2, title: '5-Factor' })
    stratSeries.setData(data.map((d) => ({ time: d.date as Time, value: d.strategy })))

    const niftyPoints = data.filter((d) => d.nifty50 != null)
    if (niftyPoints.length > 0) {
      const niftySeries = chart.addLineSeries({ color: '#60a5fa', lineWidth: 1, lineStyle: 2, title: 'NIFTY 50' })
      niftySeries.setData(niftyPoints.map((d) => ({ time: d.date as Time, value: d.nifty50 as number })))
    }

    chart.timeScale().fitContent()
    const onResize = () => {
      if (ref.current) chart.applyOptions({ width: ref.current.clientWidth })
    }
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      chart.remove()
    }
  }, [data, height])

  return <div ref={ref} className="w-full overflow-hidden rounded-md border border-slate-800" />
}
