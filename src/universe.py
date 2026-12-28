"""Universe of Indian Equities: NIFTY 50 + NIFTY Bank constituents (55+ liquid NSE stocks)
and macro/benchmark tickers for cross-asset & relative-flow factors.
"""

from typing import List

# NIFTY 50 core constituents (.NS for Yahoo Finance NSE)
NIFTY_50: List[str] = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "BAJFINANCE.NS", "ULTRACEMCO.NS", "WIPRO.NS", "NESTLEIND.NS",
    "HCLTECH.NS", "NTPC.NS", "POWERGRID.NS", "M&M.NS", "TATAMOTORS.NS",
    "TATASTEEL.NS", "JSWSTEEL.NS", "ADANIENT.NS", "ADANIPORTS.NS", "COALINDIA.NS",
    "ONGC.NS", "BAJAJFINSV.NS", "TECHM.NS", "INDUSINDBK.NS", "HINDALCO.NS",
    "GRASIM.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "APOLLOHOSP.NS",
    "EICHERMOT.NS", "HEROMOTOCO.NS", "BRITANNIA.NS", "BPCL.NS", "TATACONSUM.NS",
    "SBILIFE.NS", "HDFCLIFE.NS", "BAJAJ-AUTO.NS", "SHRIRAMFIN.NS", "TRENT.NS",
]

# Additional NIFTY Bank constituents not already in NIFTY 50
NIFTY_BANK_EXTRA: List[str] = [
    "BANKBARODA.NS", "PNB.NS", "FEDERALBNK.NS", "IDFCFIRSTB.NS",
    "AUBANK.NS", "CANBK.NS", "BANDHANBNK.NS",
]

# Extra liquid large-caps to ensure >= 55 valid stocks even if any ticker has gaps
EXTRA_LIQUID_NSE: List[str] = [
    "BEL.NS", "HAL.NS", "DLF.NS", "PIDILITIND.NS", "SIEMENS.NS",
]


def get_equity_universe() -> List[str]:
    """Return deduplicated list of 60+ Indian NSE stocks (NIFTY 50 + NIFTY Bank + liquid large caps)."""
    seen = set()
    universe = []
    for ticker in NIFTY_50 + NIFTY_BANK_EXTRA + EXTRA_LIQUID_NSE:
        if ticker not in seen:
            seen.add(ticker)
            universe.append(ticker)
    return universe


# Benchmarks & Cross-Asset Macro Tickers
BENCHMARK_NIFTY50 = "^NSEI"
BENCHMARK_NIFTYBANK = "^NSEBANK"
MACRO_INDIA_VIX = "^INDIAVIX"
MACRO_GOLD_ETF = "GOLDBEES.NS"
MACRO_NIFTY_ETF = "NIFTYBEES.NS"

# Wikipedia articles used for the Alternative Attention / Fear factor (Bonus Factor 2)
WIKIPEDIA_ATTENTION_PAGES: List[str] = [
    "NIFTY_50",
    "BSE_SENSEX",
    "Stock_market_crash",
    "Reserve_Bank_of_India",
]

# Sector classification for risk concentration limits and Live Market filtering
SECTOR_MAP = {
    "HDFCBANK.NS": "Banking", "ICICIBANK.NS": "Banking", "SBIN.NS": "Banking",
    "KOTAKBANK.NS": "Banking", "AXISBANK.NS": "Banking", "INDUSINDBK.NS": "Banking",
    "BANKBARODA.NS": "Banking", "PNB.NS": "Banking", "FEDERALBNK.NS": "Banking",
    "IDFCFIRSTB.NS": "Banking", "AUBANK.NS": "Banking", "CANBK.NS": "Banking",
    "BANDHANBNK.NS": "Banking", "YESBANK.NS": "Banking",
    "TCS.NS": "IT", "INFY.NS": "IT", "WIPRO.NS": "IT", "HCLTECH.NS": "IT",
    "TECHM.NS": "IT", "NAUKRI.NS": "IT",
    "RELIANCE.NS": "Energy", "ONGC.NS": "Energy", "BPCL.NS": "Energy",
    "NTPC.NS": "Energy", "POWERGRID.NS": "Energy", "COALINDIA.NS": "Energy",
    "TATAPOWER.NS": "Energy", "GAIL.NS": "Energy", "IOC.NS": "Energy",
    "MARUTI.NS": "Auto", "TATAMOTORS.NS": "Auto", "M&M.NS": "Auto",
    "EICHERMOT.NS": "Auto", "HEROMOTOCO.NS": "Auto", "BAJAJ-AUTO.NS": "Auto",
    "TVSMOTOR.NS": "Auto", "MOTHERSON.NS": "Auto",
    "SUNPHARMA.NS": "Pharma", "CIPLA.NS": "Pharma", "DRREDDY.NS": "Pharma",
    "DIVISLAB.NS": "Pharma", "APOLLOHOSP.NS": "Pharma", "LUPIN.NS": "Pharma",
    "AUROPHARMA.NS": "Pharma", "BIOCON.NS": "Pharma", "TORNTPHARM.NS": "Pharma",
    "HINDUNILVR.NS": "FMCG", "ITC.NS": "FMCG", "NESTLEIND.NS": "FMCG",
    "BRITANNIA.NS": "FMCG", "TATACONSUM.NS": "FMCG", "GODREJCP.NS": "FMCG",
    "DABUR.NS": "FMCG", "MARICO.NS": "FMCG", "COLPAL.NS": "FMCG", "VBL.NS": "FMCG",
    "TATASTEEL.NS": "Metals", "JSWSTEEL.NS": "Metals", "HINDALCO.NS": "Metals",
    "VEDL.NS": "Metals", "SAIL.NS": "Metals",
    "LT.NS": "Infra & CapGoods", "ULTRACEMCO.NS": "Infra & CapGoods",
    "GRASIM.NS": "Infra & CapGoods", "ADANIPORTS.NS": "Infra & CapGoods",
    "ADANIENT.NS": "Infra & CapGoods", "BEL.NS": "Infra & CapGoods",
    "HAL.NS": "Infra & CapGoods", "SIEMENS.NS": "Infra & CapGoods",
    "ABB.NS": "Infra & CapGoods", "DLF.NS": "Infra & CapGoods",
    "BAJFINANCE.NS": "Financials", "BAJAJFINSV.NS": "Financials",
    "SBILIFE.NS": "Financials", "HDFCLIFE.NS": "Financials",
    "SHRIRAMFIN.NS": "Financials", "JIOFIN.NS": "Financials",
    "LICI.NS": "Financials", "CHOLAFIN.NS": "Financials",
    "BHARTIARTL.NS": "Telecom & Consumer", "TITAN.NS": "Telecom & Consumer",
    "ASIANPAINT.NS": "Telecom & Consumer", "TRENT.NS": "Telecom & Consumer",
    "PIDILITIND.NS": "Telecom & Consumer", "DMART.NS": "Telecom & Consumer",
    "ZOMATO.NS": "Telecom & Consumer", "ETERNAL.NS": "Telecom & Consumer",
}


def get_sector(ticker: str) -> str:
    """Return sector classification for an NSE ticker."""
    return SECTOR_MAP.get(ticker.upper(), "Other")


COMPANY_NAMES = {
    "RELIANCE.NS": "Reliance Industries",
    "TCS.NS": "Tata Consultancy Services (TCS)",
    "HDFCBANK.NS": "HDFC Bank",
    "ICICIBANK.NS": "ICICI Bank",
    "INFY.NS": "Infosys",
    "HINDUNILVR.NS": "Hindustan Unilever",
    "ITC.NS": "ITC Limited",
    "SBIN.NS": "State Bank of India",
    "BHARTIARTL.NS": "Bharti Airtel",
    "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "LT.NS": "Larsen & Toubro",
    "AXISBANK.NS": "Axis Bank",
    "ASIANPAINT.NS": "Asian Paints",
    "MARUTI.NS": "Maruti Suzuki",
    "SUNPHARMA.NS": "Sun Pharmaceutical",
    "TITAN.NS": "Titan Company (Tata Group)",
    "BAJFINANCE.NS": "Bajaj Finance",
    "ULTRACEMCO.NS": "UltraTech Cement",
    "WIPRO.NS": "Wipro",
    "NESTLEIND.NS": "Nestle India",
    "HCLTECH.NS": "HCL Technologies",
    "NTPC.NS": "NTPC Limited",
    "POWERGRID.NS": "Power Grid Corp",
    "M&M.NS": "Mahindra & Mahindra",
    "TATAMOTORS.NS": "Tata Motors",
    "TATASTEEL.NS": "Tata Steel",
    "JSWSTEEL.NS": "JSW Steel",
    "ADANIENT.NS": "Adani Enterprises",
    "ADANIPORTS.NS": "Adani Ports",
    "COALINDIA.NS": "Coal India",
    "ONGC.NS": "Oil & Natural Gas Corp",
    "BAJAJFINSV.NS": "Bajaj Finserv",
    "TECHM.NS": "Tech Mahindra",
    "INDUSINDBK.NS": "IndusInd Bank",
    "HINDALCO.NS": "Hindalco Industries",
    "GRASIM.NS": "Grasim Industries",
    "CIPLA.NS": "Cipla",
    "DRREDDY.NS": "Dr. Reddy's Laboratories",
    "DIVISLAB.NS": "Divi's Laboratories",
    "APOLLOHOSP.NS": "Apollo Hospitals",
    "EICHERMOT.NS": "Eicher Motors",
    "HEROMOTOCO.NS": "Hero MotoCorp",
    "BRITANNIA.NS": "Britannia Industries",
    "BPCL.NS": "Bharat Petroleum",
    "TATACONSUM.NS": "Tata Consumer Products",
    "SBILIFE.NS": "SBI Life Insurance",
    "HDFCLIFE.NS": "HDFC Life Insurance",
    "BAJAJ-AUTO.NS": "Bajaj Auto",
    "SHRIRAMFIN.NS": "Shriram Finance",
    "TRENT.NS": "Trent Limited (Tata Group)",
    "BANKBARODA.NS": "Bank of Baroda",
    "PNB.NS": "Punjab National Bank",
    "FEDERALBNK.NS": "Federal Bank",
    "IDFCFIRSTB.NS": "IDFC First Bank",
    "AUBANK.NS": "AU Small Finance Bank",
    "CANBK.NS": "Canara Bank",
    "BANDHANBNK.NS": "Bandhan Bank",
    "BEL.NS": "Bharat Electronics",
    "HAL.NS": "Hindustan Aeronautics",
    "DLF.NS": "DLF Limited",
    "PIDILITIND.NS": "Pidilite Industries",
    "SIEMENS.NS": "Siemens India",
    "ZOMATO.NS": "Zomato / Eternal",
    "ETERNAL.NS": "Eternal (Zomato)",
    "TATAPOWER.NS": "Tata Power",
}


def get_company_name(ticker: str) -> str:
    """Return human-readable company name for an NSE ticker."""
    return COMPANY_NAMES.get(ticker.upper(), ticker.replace(".NS", "").replace(".BO", ""))
