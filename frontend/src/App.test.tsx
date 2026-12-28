import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { formatINR } from './lib/utils'

vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve({}) } as Response)))

describe('QuantEdge Terminal', () => {
  it('formats INR values cleanly', () => {
    expect(formatINR(123456.78)).toContain('1,23,456.78')
    expect(formatINR(undefined)).toBe('—')
  })

  it('renders sidebar navigation for all 7 pages and global search', () => {
    const qc = new QueryClient()
    render(
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>
    )
    expect(screen.getByText('QuantEdge')).toBeInTheDocument()
    expect(screen.getByText('Live Market')).toBeInTheDocument()
    expect(screen.getByText('Stock Analysis')).toBeInTheDocument()
    expect(screen.getByText('Strategy Performance')).toBeInTheDocument()
    expect(screen.getByText('Factor Intelligence')).toBeInTheDocument()
    expect(screen.getByText('Risk Management')).toBeInTheDocument()
    expect(screen.getByText('Backtest Lab')).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/Search company or ticker/i)).toBeInTheDocument()
  })
})
