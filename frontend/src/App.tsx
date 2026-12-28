import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  Newspaper,
  Search,
  ShieldAlert,
  TrendingUp,
  Plus,
  Star,
  Wallet,
} from 'lucide-react'
import { apiGet, apiPost } from './api/client'
import { CandlestickChart, type CandlePoint } from './components/CandlestickChart'
import { EquityChart, type EquityPoint } from './components/EquityChart'
import { Badge, Card, MetricCard } from './components/ui/primitives'
import { formatINR } from './lib/utils'

type Page =
  | 'Overview'
  | 'Live Market'
  | 'Stock Analysis'
  | 'Strategy Performance'
  | 'Factor Intelligence'
  | 'Risk Management'
  | 'Backtest Lab'
  | 'Paper Trading & Journal'
  | 'AI Assistant & Alerts'

const NAV_ITEMS: { id: Page; icon: typeof LayoutDashboard }[] = [
  { id: 'Overview', icon: LayoutDashboard },
  { id: 'Live Market', icon: Activity },
  { id: 'Stock Analysis', icon: TrendingUp },
  { id: 'Strategy Performance', icon: BarChart3 },
  { id: 'Factor Intelligence', icon: Cpu },
  { id: 'Risk Management', icon: ShieldAlert },
  { id: 'Backtest Lab', icon: FlaskConical },
  { id: 'Paper Trading & Journal', icon: Wallet },
  { id: 'AI Assistant & Alerts', icon: Bot },
]

function actionBadge(action: string) {
  if (action === 'BUY') return <Badge variant="buy">BUY</Badge>
  if (action === 'SELL') return <Badge variant="sell">SELL</Badge>
  return <Badge variant="neutral">STAY OUT</Badge>
}

export default function App() {
  const qc = useQueryClient()
  const urlPage = new URLSearchParams(window.location.search).get('page') as Page | null
  const validPages = NAV_ITEMS.map((n) => n.id)
  const [page, setPage] = useState<Page>(urlPage && validPages.includes(urlPage) ? urlPage : 'Overview')
  const [selectedTicker, setSelectedTicker] = useState('RELIANCE')
  const [recentTickers, setRecentTickers] = useState<string[]>(['RELIANCE', 'HDFCLIFE', 'TCS'])
  const [searchQuery, setSearchQuery] = useState('')
  const [searchOpen, setSearchOpen] = useState(false)
  const [timeframe, setTimeframe] = useState<'1D' | '5D' | '1M' | '3M' | '6M' | '1Y' | '5Y'>('1M')
  const [wsLive, setWsLive] = useState(true)
  const [liveWsData, setLiveWsData] = useState<any>(null)

  // Live Market filters
  const [mktCategory, setMktCategory] = useState('All')
  const [mktSector, setMktSector] = useState('All')
  const [mktFilter, setMktFilter] = useState('')

  // Strategy Performance period
  const [perfPeriod, setPerfPeriod] = useState<'in_sample' | 'out_of_sample'>('in_sample')
  const [sideFilter, setSideFilter] = useState<'All' | 'BUY' | 'SELL'>('All')

  // Backtest Lab state
  const [labStart, setLabStart] = useState('2022-01-01')
  const [labEnd, setLabEnd] = useState('2025-12-31')
  const [labCap, setLabCap] = useState(1000000)
  const [labBps, setLabBps] = useState(10)
  const [labShort, setLabShort] = useState(true)
  const [labResult, setLabResult] = useState<any>(null)
  const [labRunning, setLabRunning] = useState(false)

  // Assistant & Paper Trading state
  const [assistantQ, setAssistantQ] = useState('Why is RELIANCE showing this signal?')
  const [assistantAns, setAssistantAns] = useState<string | null>(null)
  const [assistantLoading, setAssistantLoading] = useState(false)
  const [paperShares, setPaperShares] = useState(10)

  const selectStock = (sym: string) => {
    const clean = sym.replace('.NS', '').replace('.BO', '').toUpperCase()
    setSelectedTicker(clean)
    setRecentTickers((prev) => [clean, ...prev.filter((t) => t !== clean)].slice(0, 6))
    setSearchOpen(false)
    setSearchQuery('')
    setPage('Stock Analysis')
  }

  // Queries
  const overviewQ = useQuery({
    queryKey: ['overview'],
    queryFn: () => apiGet<any>('/api/market/overview'),
  })

  const searchQ = useQuery({
    queryKey: ['search', searchQuery],
    queryFn: () => apiGet<any[]>(`/api/stocks/search?q=${encodeURIComponent(searchQuery)}`),
    enabled: searchQuery.trim().length >= 2,
  })

  const liveMktQ = useQuery({
    queryKey: ['live-market', mktCategory, mktSector, mktFilter],
    queryFn: () =>
      apiGet<any>(
        `/api/market/live?category=${encodeURIComponent(mktCategory)}&sector=${encodeURIComponent(mktSector)}&q=${encodeURIComponent(mktFilter)}`
      ),
    enabled: page === 'Live Market',
    refetchInterval: 10_000,
  })

  const analysisQ = useQuery({
    queryKey: ['analysis', selectedTicker, timeframe],
    queryFn: () => apiGet<any>(`/api/stocks/${encodeURIComponent(selectedTicker)}/analysis?timeframe=${timeframe}`),
    enabled: page === 'Stock Analysis',
  })

  // WebSocket real-time stream on Stock Analysis
  useEffect(() => {
    if (page !== 'Stock Analysis' || !wsLive) {
      setLiveWsData(null)
      return
    }
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/stocks/${encodeURIComponent(selectedTicker)}?timeframe=${timeframe}`)
    ws.onmessage = (ev) => {
      try {
        setLiveWsData(JSON.parse(ev.data))
      } catch {
        // ignore parse errors
      }
    }
    return () => ws.close()
  }, [page, selectedTicker, timeframe, wsLive])

  const perfQ = useQuery({
    queryKey: ['performance', perfPeriod],
    queryFn: () => apiGet<any>(`/api/strategy/performance?period=${perfPeriod}`),
    enabled: page === 'Strategy Performance',
  })

  const ablationQ = useQuery({
    queryKey: ['ablation'],
    queryFn: () => apiGet<any>('/api/strategy/ablation'),
    enabled: page === 'Factor Intelligence',
  })

  const riskQ = useQuery({
    queryKey: ['risk'],
    queryFn: () => apiGet<any>('/api/risk/overview'),
    enabled: page === 'Risk Management',
  })

  const alertsQ = useQuery({
    queryKey: ['alerts'],
    queryFn: () => apiGet<any>('/api/alerts'),
    refetchInterval: 30_000,
  })

  const paperQ = useQuery({
    queryKey: ['paper'],
    queryFn: () => apiGet<any>('/api/paper/state'),
    enabled: page === 'Paper Trading & Journal',
  })

  const newsQ = useQuery({
    queryKey: ['news', selectedTicker],
    queryFn: () => apiGet<any>(`/api/stocks/${encodeURIComponent(selectedTicker)}/news`),
    enabled: page === 'Stock Analysis',
  })

  const handlePaperTrade = async (side: 'BUY' | 'SELL') => {
    await apiPost('/api/paper/open', { ticker: selectedTicker, side, shares: paperShares })
    await qc.invalidateQueries({ queryKey: ['paper'] })
    setPage('Paper Trading & Journal')
  }

  const handleClosePaper = async (id: number) => {
    await apiPost(`/api/paper/close/${id}`)
    await qc.invalidateQueries({ queryKey: ['paper'] })
  }

  const handleAskAssistant = async () => {
    if (!assistantQ.trim()) return
    setAssistantLoading(true)
    try {
      const res = await apiPost<any>('/api/assistant/ask', { question: assistantQ, ticker: selectedTicker })
      setAssistantAns(res.answer)
    } finally {
      setAssistantLoading(false)
    }
  }

  const activeAnalysis = liveWsData || analysisQ.data

  const handleAddMarketStock = async (yahooTicker: string) => {
    await apiPost(`/api/stocks/add?ticker=${encodeURIComponent(yahooTicker)}`)
    await qc.invalidateQueries({ queryKey: ['overview'] })
    await qc.invalidateQueries({ queryKey: ['live-market'] })
    selectStock(yahooTicker)
  }

  const handleRunLab = async () => {
    setLabRunning(true)
    try {
      const res = await apiPost('/api/backtest/run', {
        start_date: labStart,
        end_date: labEnd,
        initial_capital: labCap,
        per_side_bps: labBps,
        allow_short: labShort,
      })
      setLabResult(res)
    } finally {
      setLabRunning(false)
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      {/* Fixed Left Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-6">
          <div className="text-lg font-bold tracking-tight text-white">QuantEdge</div>
          <div className="text-xs text-slate-400">Algorithmic Trading · Explainable AI</div>
        </div>

        <nav className="flex-1 space-y-1">
          {NAV_ITEMS.map(({ id, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setPage(id)}
              className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition ${
                page === id
                  ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30'
                  : 'text-slate-300 hover:bg-slate-800/70 hover:text-white'
              }`}
            >
              <Icon className="h-4 w-4" />
              {id}
            </button>
          ))}
        </nav>

        <div className="mt-4 border-t border-slate-800 pt-3 text-xs text-slate-400 space-y-1">
          <div className="flex items-center justify-between">
            <span>NSE Status</span>
            <Badge variant={overviewQ.data?.market_status?.status === 'MARKET OPEN' ? 'buy' : 'warn'}>
              {overviewQ.data?.market_status?.status ?? 'LOADING'}
            </Badge>
          </div>
          <div>Universe: {overviewQ.data?.universe_count ?? '—'} NSE Stocks</div>
          <div>Stack: React · FastAPI · WS</div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        {/* Top Global Header & Stock Search */}
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h1 className="text-xl font-semibold text-white">{page}</h1>
            <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
              <span>Recently Viewed:</span>
              {recentTickers.map((t) => (
                <button
                  key={t}
                  onClick={() => selectStock(t)}
                  className="rounded bg-slate-800 px-2 py-0.5 text-slate-200 hover:bg-slate-700"
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="relative w-80">
            <div className="flex items-center rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5">
              <Search className="mr-2 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onFocus={() => setSearchOpen(true)}
                onChange={(e) => {
                  setSearchQuery(e.target.value)
                  setSearchOpen(true)
                }}
                placeholder="Search company or ticker (e.g. tata, mrf)..."
                className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
              />
            </div>

            {searchOpen && searchQuery.trim().length >= 2 && (
              <div className="absolute right-0 z-50 mt-1 max-h-72 w-full overflow-y-auto rounded-md border border-slate-700 bg-slate-900 shadow-xl">
                {searchQ.isLoading && <div className="p-3 text-xs text-slate-400">Searching...</div>}
                {searchQ.data?.length === 0 && <div className="p-3 text-xs text-slate-400">No matches found.</div>}
                {searchQ.data?.map((item) => (
                  <div
                    key={item.yahoo_ticker}
                    className="flex items-center justify-between border-b border-slate-800/70 px-3 py-2 text-xs hover:bg-slate-800"
                  >
                    <button onClick={() => selectStock(item.yahoo_ticker)} className="flex-1 text-left">
                      <div className="font-semibold text-white">{item.name}</div>
                      <div className="text-slate-400">
                        {item.symbol} · {item.sector}
                      </div>
                    </button>
                    {item.source === 'market' && (
                      <button
                        onClick={() => handleAddMarketStock(item.yahoo_ticker)}
                        className="ml-2 inline-flex items-center gap-1 rounded bg-blue-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-blue-500"
                      >
                        <Plus className="h-3 w-3" /> Add
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </header>

        {/* PAGE 1: OVERVIEW */}
        {page === 'Overview' && (
          <div className="space-y-6">
            {overviewQ.isLoading ? (
              <div className="text-sm text-slate-400">Loading portfolio overview...</div>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                  <MetricCard
                    label="In-Sample Equity"
                    value={formatINR(overviewQ.data?.in_sample_metrics?.final_equity)}
                    sub={`${overviewQ.data?.in_sample_metrics?.total_return_pct?.toFixed(2)}% (2022–2025)`}
                    tone="positive"
                  />
                  <MetricCard
                    label="Out-of-Sample Equity"
                    value={formatINR(overviewQ.data?.out_of_sample_metrics?.final_equity)}
                    sub={`${overviewQ.data?.out_of_sample_metrics?.total_return_pct?.toFixed(2)}% (2026 Holdout)`}
                    tone="negative"
                  />
                  <MetricCard
                    label="In-Sample Sharpe"
                    value={overviewQ.data?.in_sample_metrics?.sharpe_ratio?.toFixed(2) ?? '—'}
                    sub={`Sortino ${overviewQ.data?.in_sample_metrics?.sortino_ratio?.toFixed(2) ?? '—'}`}
                  />
                  <MetricCard
                    label="OOS Max Drawdown"
                    value={`${overviewQ.data?.out_of_sample_metrics?.max_drawdown_pct?.toFixed(2) ?? '—'}%`}
                    sub={`Halts triggered: ${overviewQ.data?.out_of_sample_halts ?? 0}`}
                  />
                  <MetricCard
                    label="Profit Factor (IS)"
                    value={overviewQ.data?.in_sample_metrics?.profit_factor?.toFixed(2) ?? '—'}
                    sub={`Win Rate ${overviewQ.data?.in_sample_metrics?.win_rate_pct?.toFixed(1) ?? '—'}%`}
                  />
                </div>

                <Card>
                  <div className="mb-3 text-sm font-semibold text-white">In-Sample Equity Curve vs. NIFTY 50 (TradingView Lightweight Charts)</div>
                  <EquityChart data={(overviewQ.data?.equity_curve ?? []) as EquityPoint[]} />
                </Card>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <div className="mb-3 text-sm font-semibold text-emerald-400">Top Bullish Signals</div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-2">Stock</th>
                          <th>Sector</th>
                          <th>Price</th>
                          <th>Score</th>
                          <th>Signal</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overviewQ.data?.top_bullish?.map((r: any) => (
                          <tr key={r.ticker} className="border-b border-slate-800/50 hover:bg-slate-800/40">
                            <td className="py-2 font-medium text-white">
                              <button onClick={() => selectStock(r.ticker)} className="hover:underline">
                                {r.ticker}
                              </button>
                            </td>
                            <td className="text-slate-400">{r.sector}</td>
                            <td>{r.close}</td>
                            <td className="text-emerald-400">+{r.score}</td>
                            <td>{actionBadge(r.action)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>

                  <Card>
                    <div className="mb-3 text-sm font-semibold text-rose-400">Top Bearish / Weakest Signals</div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-2">Stock</th>
                          <th>Sector</th>
                          <th>Price</th>
                          <th>Score</th>
                          <th>Signal</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overviewQ.data?.top_bearish?.map((r: any) => (
                          <tr key={r.ticker} className="border-b border-slate-800/50 hover:bg-slate-800/40">
                            <td className="py-2 font-medium text-white">
                              <button onClick={() => selectStock(r.ticker)} className="hover:underline">
                                {r.ticker}
                              </button>
                            </td>
                            <td className="text-slate-400">{r.sector}</td>
                            <td>{r.close}</td>
                            <td className="text-rose-400">{r.score}</td>
                            <td>{actionBadge(r.action)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>
                </div>
              </>
            )}
          </div>
        )}

        {/* PAGE 2: LIVE MARKET */}
        {page === 'Live Market' && (
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={mktCategory}
                onChange={(e) => setMktCategory(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
              >
                <option value="All">All Universe</option>
                <option value="My Watchlist">My Watchlist</option>
                <option value="NIFTY 50">NIFTY 50</option>
                <option value="Banking">Banking</option>
                <option value="Strong Signals">Strong Signals (BUY/SELL)</option>
              </select>

              <select
                value={mktSector}
                onChange={(e) => setMktSector(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
              >
                <option value="All">All Sectors</option>
                {liveMktQ.data?.sectors?.map((s: string) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <input
                type="text"
                value={mktFilter}
                onChange={(e) => setMktFilter(e.target.value)}
                placeholder="Filter by stock name..."
                className="rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
              />
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2">Stock</th>
                    <th>Company</th>
                    <th>Sector</th>
                    <th>Last Price</th>
                    <th>Change %</th>
                    <th>Day H / L</th>
                    <th>Volume</th>
                    <th>Score</th>
                    <th>Signal</th>
                  </tr>
                </thead>
                <tbody>
                  {liveMktQ.data?.rows?.map((r: any) => (
                    <tr key={r.ticker} className="border-b border-slate-800/50 hover:bg-slate-800/40">
                      <td className="py-2 font-semibold text-white">
                        <button onClick={() => selectStock(r.ticker)} className="hover:underline">
                          {r.ticker}
                        </button>
                      </td>
                      <td className="text-slate-300">{r.company}</td>
                      <td className="text-slate-400">{r.sector}</td>
                      <td>{r.last_price}</td>
                      <td className={r.change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {r.change_pct >= 0 ? '+' : ''}
                        {r.change_pct}%
                      </td>
                      <td className="text-slate-400">
                        {r.day_high} / {r.day_low}
                      </td>
                      <td>{r.volume.toLocaleString()}</td>
                      <td>{r.score}</td>
                      <td>{actionBadge(r.signal)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {/* PAGE 3: STOCK ANALYSIS */}
        {page === 'Stock Analysis' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-white">
                  {activeAnalysis?.company ?? selectedTicker} ({selectedTicker})
                </h2>
                <div className="text-xs text-slate-400">
                  {activeAnalysis?.sector} · {activeAnalysis?.history_days ?? '—'} trading days · Synced: {activeAnalysis?.synced_at ?? '—'}
                </div>
              </div>

              <div className="flex items-center gap-2">
                {(['1D', '5D', '1M', '3M', '6M', '1Y', '5Y'] as const).map((tf) => (
                  <button
                    key={tf}
                    onClick={() => setTimeframe(tf)}
                    className={`rounded px-2.5 py-1 text-xs font-medium ${
                      timeframe === tf ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {tf}
                  </button>
                ))}
                <button
                  onClick={() => setWsLive((v) => !v)}
                  className={`rounded px-2.5 py-1 text-xs font-medium ${
                    wsLive ? 'bg-emerald-600/20 text-emerald-400 border border-emerald-500/40' : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {wsLive ? 'WS Live: ON' : 'WS Live: OFF'}
                </button>
                <button
                  onClick={() => apiPost(`/api/watchlist/${selectedTicker}`)}
                  className="inline-flex items-center gap-1 rounded bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                >
                  <Star className="h-3.5 w-3.5 text-amber-400" /> Watchlist
                </button>
              </div>
            </div>

            {activeAnalysis ? (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
                  <MetricCard
                    label="Live Price (LTP)"
                    value={activeAnalysis.quote.ltp.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                    sub={`${activeAnalysis.quote.change >= 0 ? '+' : ''}${activeAnalysis.quote.change.toFixed(2)} (${activeAnalysis.quote.change_pct.toFixed(2)}%)`}
                    tone={activeAnalysis.quote.change >= 0 ? 'positive' : 'negative'}
                  />
                  <MetricCard label="Open / Prev" value={`${activeAnalysis.quote.open.toFixed(1)} / ${activeAnalysis.quote.prev_close.toFixed(1)}`} />
                  <MetricCard label="Day H / L" value={`${activeAnalysis.quote.high.toFixed(1)} / ${activeAnalysis.quote.low.toFixed(1)}`} />
                  <MetricCard label="Volume" value={activeAnalysis.quote.volume.toLocaleString()} />
                  <MetricCard label="RSI(14) / ATR(14)" value={`${activeAnalysis.quote.rsi_14} / ${activeAnalysis.quote.atr_14}`} />
                  <MetricCard label="52W H / L" value={`${activeAnalysis.quote.week_52_high.toFixed(0)} / ${activeAnalysis.quote.week_52_low.toFixed(0)}`} />
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                  <Card className="lg:col-span-2">
                    <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
                      <span>
                        {timeframe} Chart · {activeAnalysis.chart.is_intraday ? 'Intraday Bars (5m/30m)' : 'Daily Historical Bars + EMA 12/36'}
                      </span>
                      <span>TradingView Lightweight Charts</span>
                    </div>
                    <CandlestickChart
                      candles={(activeAnalysis.chart.candles ?? []) as CandlePoint[]}
                      isIntraday={activeAnalysis.chart.is_intraday}
                      stopLoss={activeAnalysis.decision.stop_loss}
                      target={activeAnalysis.decision.target}
                    />
                  </Card>

                  <Card className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-white">AI Decision & Trade Explanation</span>
                      {actionBadge(activeAnalysis.decision.action)}
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div className="rounded bg-slate-950 p-2">
                        <div className="text-slate-400">Composite Score</div>
                        <div className="text-base font-bold text-white">{activeAnalysis.decision.composite_score}</div>
                      </div>
                      <div className="rounded bg-slate-950 p-2">
                        <div className="text-slate-400">Signal Strength</div>
                        <div className="text-base font-bold text-blue-400">{activeAnalysis.decision.signal_strength}</div>
                      </div>
                    </div>

                    {activeAnalysis.decision.stop_loss && (
                      <div className="rounded border border-slate-800 bg-slate-950 p-2.5 text-xs">
                        <span className="font-semibold text-slate-200">Trade Plan:</span> Entry {activeAnalysis.quote.ltp.toFixed(2)} · Stop{' '}
                        <span className="text-rose-400">{activeAnalysis.decision.stop_loss}</span> · Target{' '}
                        <span className="text-emerald-400">{activeAnalysis.decision.target}</span>
                      </div>
                    )}

                    <div className="text-xs">
                      <div className="font-semibold text-slate-300">1. Why this signal?</div>
                      <p className="mt-0.5 text-slate-400">{activeAnalysis.decision.reason}</p>
                    </div>

                    <div className="text-xs">
                      <div className="font-semibold text-emerald-400">
                        2. Supporting Bullish Factors ({activeAnalysis.decision.bullish_count})
                      </div>
                      <ul className="mt-1 list-disc pl-4 text-slate-300">
                        {activeAnalysis.decision.bullish_factors.length > 0 ? (
                          activeAnalysis.decision.bullish_factors.map((f: string) => <li key={f}>{f}</li>)
                        ) : (
                          <li className="text-slate-500">None</li>
                        )}
                      </ul>
                    </div>

                    <div className="text-xs">
                      <div className="font-semibold text-rose-400">
                        3. Opposing Bearish Factors ({activeAnalysis.decision.bearish_count})
                      </div>
                      <ul className="mt-1 list-disc pl-4 text-slate-300">
                        {activeAnalysis.decision.bearish_factors.length > 0 ? (
                          activeAnalysis.decision.bearish_factors.map((f: string) => <li key={f}>{f}</li>)
                        ) : (
                          <li className="text-slate-500">None</li>
                        )}
                      </ul>
                    </div>

                    <div className="text-xs text-slate-400">
                      Factor Agreement: <strong className="text-white">{activeAnalysis.decision.factor_agreement}%</strong>
                    </div>

                    <div className="flex items-center gap-2 border-t border-slate-800 pt-2">
                      <input
                        type="number"
                        min={1}
                        value={paperShares}
                        onChange={(e) => setPaperShares(Math.max(1, Number(e.target.value)))}
                        className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
                      />
                      <button
                        onClick={() => handlePaperTrade('BUY')}
                        className="flex-1 rounded bg-emerald-600 px-2 py-1 text-xs font-medium text-white hover:bg-emerald-500"
                      >
                        Paper BUY
                      </button>
                      <button
                        onClick={() => handlePaperTrade('SELL')}
                        className="flex-1 rounded bg-rose-600 px-2 py-1 text-xs font-medium text-white hover:bg-rose-500"
                      >
                        Paper SELL
                      </button>
                    </div>
                  </Card>
                </div>

                {/* Market News & Events (separate from 5-factor model) */}
                <Card>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-white">
                      <Newspaper className="h-4 w-4 text-blue-400" /> Market News & Events ({selectedTicker})
                    </span>
                    <span className="text-xs text-slate-400">Informational only — separate from 5-factor model</span>
                  </div>
                  {newsQ.data?.items?.length ? (
                    <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                      {newsQ.data.items.map((n: any, idx: number) => (
                        <a
                          key={idx}
                          href={n.link || '#'}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded border border-slate-800 bg-slate-950/70 p-2.5 text-xs hover:border-slate-700"
                        >
                          <div className="font-medium text-slate-200">{n.title}</div>
                          <div className="mt-1 text-slate-500">
                            {n.publisher} {n.published ? `· ${n.published}` : ''}
                          </div>
                        </a>
                      ))}
                    </div>
                  ) : (
                    <div className="text-xs text-slate-400">No recent headlines returned for {selectedTicker}.</div>
                  )}
                </Card>
              </>
            ) : (
              <Card>Loading live analysis for {selectedTicker}...</Card>
            )}
          </div>
        )}

        {/* PAGE 4: STRATEGY PERFORMANCE */}
        {page === 'Strategy Performance' && (
          <div className="space-y-4">
            <div className="flex gap-2">
              <button
                onClick={() => setPerfPeriod('in_sample')}
                className={`rounded px-3 py-1.5 text-xs font-medium ${perfPeriod === 'in_sample' ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'}`}
              >
                In-Sample (2022–2025)
              </button>
              <button
                onClick={() => setPerfPeriod('out_of_sample')}
                className={`rounded px-3 py-1.5 text-xs font-medium ${perfPeriod === 'out_of_sample' ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'}`}
              >
                Unseen Out-of-Sample (2026)
              </button>
            </div>

            {perfQ.data && (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
                  <MetricCard label="Total Return" value={`${perfQ.data.metrics.total_return_pct?.toFixed(2)}%`} />
                  <MetricCard label="CAGR" value={`${perfQ.data.metrics.cagr_pct?.toFixed(2)}%`} />
                  <MetricCard label="Sharpe / Sortino" value={`${perfQ.data.metrics.sharpe_ratio?.toFixed(2)} / ${perfQ.data.metrics.sortino_ratio?.toFixed(2)}`} />
                  <MetricCard label="Calmar" value={perfQ.data.metrics.calmar_ratio?.toFixed(2)} />
                  <MetricCard label="Max Drawdown" value={`${perfQ.data.metrics.max_drawdown_pct?.toFixed(2)}%`} />
                  <MetricCard label="Turnover" value={`${perfQ.data.metrics.turnover_pct?.toFixed(0)}%`} />
                </div>

                <Card>
                  <div className="mb-2 text-sm font-semibold text-white">Equity Curve vs. Benchmarks</div>
                  <EquityChart data={perfQ.data.equity_curve} />
                </Card>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <div className="mb-2 text-sm font-semibold text-white">Benchmark Comparison</div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-1.5">Strategy</th>
                          <th>Return %</th>
                          <th>CAGR %</th>
                          <th>Sharpe</th>
                          <th>Max DD %</th>
                        </tr>
                      </thead>
                      <tbody>
                        {perfQ.data.benchmarks.map((b: any) => (
                          <tr key={b.Strategy} className="border-b border-slate-800/50">
                            <td className="py-1.5 font-medium text-white">{b.Strategy}</td>
                            <td>{b.Total_Return_Pct}%</td>
                            <td>{b.CAGR_Pct}%</td>
                            <td>{b.Sharpe_Ratio}</td>
                            <td>{b.Max_Drawdown_Pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>

                  <Card>
                    <div className="mb-2 text-sm font-semibold text-white">Market-Regime Performance</div>
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-1.5">Regime</th>
                          <th>Days</th>
                          <th>Ann Ret %</th>
                          <th>Sharpe</th>
                        </tr>
                      </thead>
                      <tbody>
                        {perfQ.data.regimes.map((r: any) => (
                          <tr key={r.Regime} className="border-b border-slate-800/50">
                            <td className="py-1.5 font-medium text-white">{r.Regime}</td>
                            <td>{r.Trading_Days}</td>
                            <td>{r.Ann_Return_Pct}%</td>
                            <td>{r.Sharpe_Ratio}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>
                </div>

                <Card>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-sm font-semibold text-white">Trade Log</span>
                    <div className="flex gap-2 text-xs">
                      {(['All', 'BUY', 'SELL'] as const).map((s) => (
                        <button
                          key={s}
                          onClick={() => setSideFilter(s)}
                          className={`rounded px-2 py-0.5 ${sideFilter === s ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'}`}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="max-h-72 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-1.5">Ticker</th>
                          <th>Side</th>
                          <th>Entry</th>
                          <th>Exit</th>
                          <th>Net PnL</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {perfQ.data.trades
                          .filter((t: any) => sideFilter === 'All' || t.Side === sideFilter)
                          .slice(0, 50)
                          .map((t: any, i: number) => (
                            <tr key={i} className="border-b border-slate-800/50">
                              <td className="py-1.5 font-medium text-white">{t.Ticker}</td>
                              <td>{actionBadge(t.Side)}</td>
                              <td>{t.Entry_Date}</td>
                              <td>{t.Exit_Date}</td>
                              <td className={t.Net_PnL >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{t.Net_PnL}</td>
                              <td className="text-slate-400">{t.Entry_Reason}</td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </>
            )}
          </div>
        )}

        {/* PAGE 5: FACTOR INTELLIGENCE */}
        {page === 'Factor Intelligence' && ablationQ.data && (
          <div className="space-y-4">
            <Card>
              <div className="mb-2 text-sm font-semibold text-white">5 Evidence-Selected Factors & Weights</div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
                {ablationQ.data.weights.map((w: any) => (
                  <MetricCard key={w.key} label={w.label} value={`${(w.weight * 100).toFixed(0)}%`} sub={w.key} />
                ))}
              </div>
            </Card>

            <Card>
              <div className="mb-2 text-sm font-semibold text-white">Leave-One-Out Factor Ablation Study</div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-1.5">Variant</th>
                    <th>Return %</th>
                    <th>CAGR %</th>
                    <th>Sharpe</th>
                    <th>Max DD %</th>
                    <th>Profit Factor</th>
                    <th>Helped</th>
                  </tr>
                </thead>
                <tbody>
                  {ablationQ.data.ablation.map((a: any) => (
                    <tr key={a.Variant} className="border-b border-slate-800/50">
                      <td className="py-1.5 font-medium text-white">{a.Variant}</td>
                      <td>{a.Total_Return_Pct}%</td>
                      <td>{a.CAGR_Pct}%</td>
                      <td>{a.Sharpe_Ratio}</td>
                      <td>{a.Max_Drawdown_Pct}%</td>
                      <td>{a.Profit_Factor}</td>
                      <td className="text-slate-300">{a.Helped_Return}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>

            <Card>
              <div className="mb-2 text-sm font-semibold text-white">Factor Correlation Matrix</div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-1.5">Factor</th>
                    {ablationQ.data.correlation.labels.map((l: string) => (
                      <th key={l}>{l}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ablationQ.data.correlation.labels.map((l: string, i: number) => (
                    <tr key={l} className="border-b border-slate-800/50">
                      <td className="py-1.5 font-medium text-white">{l}</td>
                      {ablationQ.data.correlation.matrix[i].map((v: number, j: number) => (
                        <td key={j}>{v.toFixed(3)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
        )}

        {/* PAGE 6: RISK MANAGEMENT */}
        {page === 'Risk Management' && riskQ.data && (
          <div className="space-y-4">
            <Card className={riskQ.data.status === 'RED' ? 'border-rose-500/50 bg-rose-950/20' : 'border-emerald-500/50 bg-emerald-950/20'}>
              <div className="text-sm font-semibold text-white">
                Circuit Breaker Status: {riskQ.data.status} · OOS Max Drawdown: {riskQ.data.out_of_sample_max_dd_pct.toFixed(2)}% (Limit {riskQ.data.limits.max_portfolio_drawdown_pct}%)
              </div>
            </Card>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricCard label="Risk / Trade" value={`${riskQ.data.limits.risk_per_trade_pct}%`} sub={`Max Pos ${riskQ.data.limits.max_position_pct}%`} />
              <MetricCard label="Hard Stop Cap" value={`${riskQ.data.limits.max_trade_loss_pct}%`} sub={`${riskQ.data.limits.atr_stop_multiplier}x ATR(14)`} />
              <MetricCard label="Sector Cap" value={`${riskQ.data.limits.max_sector_positions} / sector`} sub={`Max Open ${riskQ.data.limits.max_open_positions}`} />
              <MetricCard label="Max Leverage" value={`${riskQ.data.limits.max_portfolio_leverage}x`} sub={`Daily Loss Limit ${riskQ.data.limits.max_daily_loss_pct}%`} />
            </div>

            <Card>
              <div className="mb-2 text-sm font-semibold text-white">Transaction Cost Sensitivity (0x – 3x)</div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-1.5">Multiplier</th>
                    <th>Per-Side Bps</th>
                    <th>Total Return %</th>
                    <th>Sharpe</th>
                    <th>Max DD %</th>
                    <th>Costs (INR)</th>
                  </tr>
                </thead>
                <tbody>
                  {riskQ.data.cost_sensitivity.map((c: any) => (
                    <tr key={c.Cost_Multiplier} className="border-b border-slate-800/50">
                      <td className="py-1.5 font-medium text-white">{c.Cost_Multiplier}</td>
                      <td>{c.Per_Side_Bps}</td>
                      <td>{c.Total_Return_Pct}%</td>
                      <td>{c.Sharpe_Ratio}</td>
                      <td>{c.Max_Drawdown_Pct}%</td>
                      <td>{c.Total_Costs_INR}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
        )}

        {/* PAGE 7: BACKTEST LAB */}
        {page === 'Backtest Lab' && (
          <Card className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <div>
                <label className="text-xs text-slate-400">Start Date</label>
                <input value={labStart} onChange={(e) => setLabStart(e.target.value)} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm" />
              </div>
              <div>
                <label className="text-xs text-slate-400">End Date</label>
                <input value={labEnd} onChange={(e) => setLabEnd(e.target.value)} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm" />
              </div>
              <div>
                <label className="text-xs text-slate-400">Capital (INR)</label>
                <input type="number" value={labCap} onChange={(e) => setLabCap(Number(e.target.value))} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm" />
              </div>
              <div>
                <label className="text-xs text-slate-400">Per-Side Cost (bps)</label>
                <input type="number" value={labBps} onChange={(e) => setLabBps(Number(e.target.value))} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm" />
              </div>
              <div className="flex items-end">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={labShort} onChange={(e) => setLabShort(e.target.checked)} /> Allow Short
                </label>
              </div>
            </div>

            <button
              onClick={handleRunLab}
              disabled={labRunning}
              className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {labRunning ? 'Running Backtest...' : 'Run Custom Backtest'}
            </button>

            {labResult && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <MetricCard label="Return" value={`${labResult.metrics.total_return_pct?.toFixed(2)}%`} />
                <MetricCard label="Sharpe" value={labResult.metrics.sharpe_ratio?.toFixed(2)} />
                <MetricCard label="Max DD" value={`${labResult.metrics.max_drawdown_pct?.toFixed(2)}%`} />
                <MetricCard label="Trades" value={String(labResult.trade_count)} />
              </div>
            )}
          </Card>
        )}

        {/* PAGE 8: PAPER TRADING & TRADE JOURNAL */}
        {page === 'Paper Trading & Journal' && paperQ.data && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <MetricCard label="Virtual Cash" value={formatINR(paperQ.data.cash)} />
              <MetricCard
                label="Unrealized PnL"
                value={formatINR(paperQ.data.unrealized_pnl)}
                tone={paperQ.data.unrealized_pnl >= 0 ? 'positive' : 'negative'}
              />
              <MetricCard label="Total Paper Equity" value={formatINR(paperQ.data.total_equity)} />
            </div>

            <Card>
              <div className="mb-2 text-sm font-semibold text-white">Open Paper Positions ({paperQ.data.positions.length})</div>
              {paperQ.data.positions.length === 0 ? (
                <div className="text-xs text-slate-400">No open paper positions. Go to Stock Analysis to simulate a Paper BUY or SELL.</div>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-1.5">Ticker</th>
                      <th>Side</th>
                      <th>Shares</th>
                      <th>Entry</th>
                      <th>LTP</th>
                      <th>Stop Loss</th>
                      <th>Unrealized PnL</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paperQ.data.positions.map((p: any) => (
                      <tr key={p.id} className="border-b border-slate-800/50">
                        <td className="py-1.5 font-medium text-white">{p.ticker}</td>
                        <td>{actionBadge(p.side)}</td>
                        <td>{p.shares}</td>
                        <td>{p.entry_price}</td>
                        <td>{p.ltp}</td>
                        <td>{p.stop_loss ?? '—'}</td>
                        <td className={p.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{formatINR(p.unrealized_pnl)}</td>
                        <td>
                          <button
                            onClick={() => handleClosePaper(p.id)}
                            className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-200 hover:bg-slate-700"
                          >
                            Close
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>

            <Card>
              <div className="mb-2 text-sm font-semibold text-white">Trade Journal ({paperQ.data.journal.length} Closed Trades)</div>
              {paperQ.data.journal.length === 0 ? (
                <div className="text-xs text-slate-400">Closed paper trades will be recorded here with entry reasons, factor scores, and P&L.</div>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-1.5">Ticker</th>
                      <th>Side</th>
                      <th>Entry → Exit</th>
                      <th>Hold Days</th>
                      <th>Net PnL</th>
                      <th>Entry Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paperQ.data.journal.map((j: any) => (
                      <tr key={j.id} className="border-b border-slate-800/50">
                        <td className="py-1.5 font-medium text-white">{j.ticker}</td>
                        <td>{actionBadge(j.side)}</td>
                        <td>
                          {j.entry_price} → {j.exit_price}
                        </td>
                        <td>{j.holding_days}d</td>
                        <td className={j.net_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{formatINR(j.net_pnl)}</td>
                        <td className="text-slate-400">{j.entry_reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          </div>
        )}

        {/* PAGE 9: AI ASSISTANT & SIGNAL ALERTS */}
        {page === 'AI Assistant & Alerts' && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Bot className="h-4 w-4 text-blue-400" /> AI Trading Research Assistant (Engine-Grounded)
              </div>
              <div className="flex gap-2">
                <input
                  value={assistantQ}
                  onChange={(e) => setAssistantQ(e.target.value)}
                  placeholder="Ask e.g. 'Why is RELIANCE showing BUY?' or 'Explain HDFCLIFE'"
                  className="flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm"
                />
                <button
                  onClick={handleAskAssistant}
                  disabled={assistantLoading}
                  className="rounded bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
                >
                  {assistantLoading ? 'Analyzing...' : 'Ask'}
                </button>
              </div>
              {assistantAns && (
                <div className="whitespace-pre-line rounded border border-slate-800 bg-slate-950 p-3 text-xs leading-relaxed text-slate-200">
                  {assistantAns}
                </div>
              )}
            </Card>

            <Card className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-2 text-sm font-semibold text-white">
                  <Bell className="h-4 w-4 text-amber-400" /> Signal & Risk Alerts ({alertsQ.data?.count ?? 0})
                </span>
              </div>
              <div className="max-h-96 space-y-2 overflow-y-auto">
                {alertsQ.data?.alerts?.map((a: any, idx: number) => (
                  <div
                    key={idx}
                    className={`rounded border p-2.5 text-xs ${
                      a.severity === 'HIGH' ? 'border-rose-500/40 bg-rose-950/20 text-rose-200' : 'border-slate-800 bg-slate-950 text-slate-200'
                    }`}
                  >
                    <div className="font-semibold">
                      [{a.type}] {a.ticker}
                    </div>
                    <div className="mt-0.5 text-slate-300">{a.message}</div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}
      </main>
    </div>
  )
}
