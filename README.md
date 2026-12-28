# QuantEdge — 5-Factor Trading Decision System (React + FastAPI)

An explainable 5-factor algorithmic trading decision system, backtester, and 7-page trading terminal for **62 Indian NSE equities** (NIFTY 50 + NIFTY Bank + liquid large caps), supporting **both Long (`BUY`) and Short (`SELL`)** positions.

## Tech Stack
* **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui-style primitives, TradingView Lightweight Charts, TanStack Query
* **Backend:** FastAPI, Uvicorn (REST + WebSocket `/ws/stocks/{ticker}`)
* **Data & Analytics:** Pandas, NumPy, yfinance, Wikimedia REST API
* **Storage:** Parquet (`data/*.parquet`) + SQLite/PostgreSQL (`src/storage.py`)
* **Testing:** Pytest (10 tests) + Vitest (2 tests)

## Quick Setup & Run

### 1. Backend (FastAPI + Python)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_backtest.py
uvicorn api:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + TypeScript + Vite)
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser.

## Run Tests
```powershell
# Backend tests (Pytest)
.\.venv\Scripts\python.exe -m pytest -v

# Frontend tests (Vitest)
cd frontend
npm test
```
