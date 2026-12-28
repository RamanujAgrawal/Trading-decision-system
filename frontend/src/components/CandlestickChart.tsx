import { useEffect, useRef } from 'react'
import { createChart, ColorType, CrosshairMode, type IChartApi, type Time } from 'lightweight-charts'

export interface CandlePoint {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  ema12?: number | null
  ema36?: number | null
}

export function CandlestickChart({
  candles,
  isIntraday,
  showEMA = true,
  stopLoss,
  target,
  height = 400,
}: {
  candles: CandlePoint[]
  isIntraday: boolean
  showEMA?: boolean
  stopLoss?: number | null
  target?: number | null
  height?: number
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)

  useEffect(() => {
    const el = containerRef.current
    if (!el || candles.length === 0) return

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: '#0f172a' },
        textColor: '#94a3b8',
      },
      grid: {
        vertLines: { color: 'rgba(148, 163, 184, 0.08)' },
        horzLines: { color: 'rgba(148, 163, 184, 0.08)' },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: '#1e293b' },
      timeScale: {
        borderColor: '#1e293b',
        timeVisible: isIntraday,
        secondsVisible: false,
      },
      width: el.clientWidth,
      height,
    })
    chartRef.current = chart

    const toTime = (t: string): Time => {
      if (isIntraday && t.includes(' ')) {
        return Math.floor(new Date(t.replace(' ', 'T')).getTime() / 1000) as Time
      }
      return t as Time
    }

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#ef4444',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    })

    candleSeries.setData(
      candles.map((c) => ({
        time: toTime(c.time),
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    )

    if (stopLoss) {
      candleSeries.createPriceLine({
        price: stopLoss,
        color: '#ef4444',
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'Stop Loss',
      })
    }
    if (target) {
      candleSeries.createPriceLine({
        price: target,
        color: '#10b981',
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'Target',
      })
    }

    const volumeSeries = chart.addHistogramSeries({
      color: '#334155',
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    })
    volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } })
    volumeSeries.setData(
      candles.map((c) => ({
        time: toTime(c.time),
        value: c.volume,
        color: c.close >= c.open ? 'rgba(16, 185, 129, 0.25)' : 'rgba(239, 68, 68, 0.25)',
      }))
    )

    if (showEMA && !isIntraday) {
      const ema12Data = candles.filter((c) => c.ema12 != null).map((c) => ({ time: toTime(c.time), value: c.ema12 as number }))
      const ema36Data = candles.filter((c) => c.ema36 != null).map((c) => ({ time: toTime(c.time), value: c.ema36 as number }))
      if (ema12Data.length) {
        const s12 = chart.addLineSeries({ color: '#60a5fa', lineWidth: 1 })
        s12.setData(ema12Data)
      }
      if (ema36Data.length) {
        const s36 = chart.addLineSeries({ color: '#f59e0b', lineWidth: 1 })
        s36.setData(ema36Data)
      }
    }

    chart.timeScale().fitContent()

    const handleResize = () => {
      if (containerRef.current) chart.applyOptions({ width: containerRef.current.clientWidth })
    }
    window.addEventListener('resize', handleResize)
    return () => {
      window.removeEventListener('resize', handleResize)
      chart.remove()
    }
  }, [candles, isIntraday, showEMA, stopLoss, target, height])

  return <div ref={containerRef} className="w-full overflow-hidden rounded-md border border-slate-800" />
}
