# 5-Factor Trading Decision System — Backtest Report

**Universe:** 62 Indian NSE Equities (NIFTY 50 + NIFTY Bank + Liquid Large Caps) — Long & Short

## 1. In-Sample Performance
| Metric | Value |
| :--- | :--- |
| Initial Capital | INR 1,000,000 |
| Final Equity | INR 1,484,263 |
| Total Return | +48.43% |
| CAGR | +10.60% |
| Annual Volatility | 16.21% |
| Sharpe Ratio | 0.70 |
| Sortino Ratio | 0.86 |
| Calmar Ratio | 0.43 |
| Largest Drawdown | 24.58% |
| Total Trades | 263 (Long: 149, Short: 114) |
| Win Rate | 22.43% (Long: 26.8%, Short: 16.7%) |
| Profit Factor | 1.25 |
| Expectancy / Trade | INR 1,083.38 |
| Avg Holding Days | 48.9 |
| Max Consecutive Losses | 30 |
| Market Exposure | 94.1% |
| Portfolio Turnover | 5098.2% |
| Trading Sessions | 988 |
| Total Trading Costs | INR 30,213.45 |
| Months Hit Target | 18 / 48 |
| Drawdown Halts Triggered | 4 |


## 2. Unseen Out-of-Sample Performance
| Metric | Value |
| :--- | :--- |
| Initial Capital | INR 1,000,000 |
| Final Equity | INR 743,755 |
| Total Return | -25.62% |
| CAGR | -26.91% |
| Annual Volatility | 13.68% |
| Sharpe Ratio | -2.25 |
| Sortino Ratio | -2.93 |
| Calmar Ratio | -0.92 |
| Largest Drawdown | 29.36% |
| Total Trades | 115 (Long: 58, Short: 57) |
| Win Rate | 14.78% (Long: 19.0%, Short: 10.5%) |
| Profit Factor | 0.31 |
| Expectancy / Trade | INR -2,607.85 |
| Avg Holding Days | 24.1 |
| Max Consecutive Losses | 33 |
| Market Exposure | 90.8% |
| Portfolio Turnover | 2389.3% |
| Trading Sessions | 238 |
| Total Trading Costs | INR 10,286.24 |
| Months Hit Target | 0 / 12 |
| Drawdown Halts Triggered | 2 |


## 3. Monthly Returns vs. Target (Out-of-Sample)
| Month   |       End_Equity |   Monthly_Return_Pct |   Target_Pct | Met_Target   |
|:--------|-----------------:|---------------------:|-------------:|:-------------|
| 2026-01 |      1.00412e+06 |            0.412464  |          2.5 | False        |
| 2026-02 | 999654           |           -0.445179  |          2.5 | False        |
| 2026-03 | 957854           |           -4.18154   |          2.5 | False        |
| 2026-04 | 885788           |           -7.52366   |          2.5 | False        |
| 2026-05 | 869728           |           -1.81308   |          2.5 | False        |
| 2026-06 | 826210           |           -5.00359   |          2.5 | False        |
| 2026-07 | 841037           |            1.79453   |          2.5 | False        |
| 2026-08 | 840529           |           -0.0604204 |          2.5 | False        |
| 2026-09 | 794164           |           -5.51608   |          2.5 | False        |
| 2026-10 | 777739           |           -2.06826   |          2.5 | False        |
| 2026-11 | 742050           |           -4.58888   |          2.5 | False        |
| 2026-12 | 743755           |            0.229803  |          2.5 | False        |

## 4. Factor Ablation Study (In-Sample Leave-One-Out)
| Variant                     | Dropped_Factor      |   Total_Return_Pct |   CAGR_Pct |   Sharpe_Ratio |   Max_Drawdown_Pct |   Profit_Factor |   Win_Rate_Pct |   Total_Trades | Helped_Return                           |
|:----------------------------|:--------------------|-------------------:|-----------:|---------------:|-------------------:|----------------:|---------------:|---------------:|:----------------------------------------|
| All 5 Factors (Baseline)    | None                |              48.43 |      10.6  |           0.7  |              24.58 |            1.25 |          22.43 |            263 | -                                       |
| Without trend_momentum      | trend_momentum      |             -18.69 |      -5.14 |          -0.41 |              34.92 |            0.81 |          30.57 |            471 | Yes (dRet +67.12%, dSharpe +1.11)       |
| Without mean_reversion      | mean_reversion      |              40.15 |       8.99 |           0.63 |              25.62 |            1.22 |          29.79 |            329 | Yes (dRet +8.28%, dSharpe +0.07)        |
| Without volatility_regime   | volatility_regime   |              49.15 |      10.74 |           0.71 |              23.76 |            1.36 |          30.23 |            258 | No (Mixed) (dRet -0.73%, dSharpe -0.00) |
| Without volume_confirmation | volume_confirmation |               7.93 |       1.97 |           0.21 |              27.45 |            0.98 |          21.85 |            270 | Yes (dRet +40.49%, dSharpe +0.49)       |
| Without relative_flow       | relative_flow       |               1.94 |       0.49 |           0.11 |              28.49 |            0.95 |          19.43 |            283 | Yes (dRet +46.48%, dSharpe +0.59)       |

## 5. Benchmark Comparison (In-Sample)
| Strategy                    |   Total_Return_Pct |   CAGR_Pct |   Sharpe_Ratio |   Max_Drawdown_Pct |
|:----------------------------|-------------------:|-----------:|---------------:|-------------------:|
| 5-Factor Strategy           |              48.43 |      10.6  |           0.7  |              24.58 |
| NIFTY 50 (Buy & Hold)       |              48.25 |      10.56 |           0.81 |              16.47 |
| Equal-Weight Universe       |             110.02 |      20.84 |           1.37 |              18.54 |
| Simple EMA 12/36 (NIFTY 50) |              36.4  |       8.24 |           0.84 |              13.19 |

## 6. Market-Regime Performance (In-Sample)
| Regime_Type   | Regime          |   Trading_Days |   Ann_Return_Pct |   Sharpe_Ratio |   Positive_Days_Pct |
|:--------------|:----------------|---------------:|-----------------:|---------------:|--------------------:|
| Trend Regime  | Bear Market     |            259 |           -56.11 |          -3.04 |                40.2 |
| Trend Regime  | Bull Market     |            446 |            55.31 |           3.84 |                59.2 |
| Trend Regime  | Sideways Market |            283 |             3.97 |           0.25 |                47.7 |
| Vol Regime    | High Volatility |            494 |             7.63 |           0.41 |                48   |
| Vol Regime    | Low Volatility  |            494 |            15.16 |           1.13 |                53.8 |

## 7. Sample Trade Reasons (Last 10 Out-of-Sample Trades)
| Ticker        | Side   | Entry_Date   | Exit_Date   |   Net_PnL | Exit_Reason   | Entry_Reason                                                                                                                            |
|:--------------|:-------|:-------------|:------------|----------:|:--------------|:----------------------------------------------------------------------------------------------------------------------------------------|
| M&M.NS        | SELL   | 2026-10-05   | 2026-11-05  |  -3800.82 | STOP_LOSS_GAP | SELL [Moderate, Score -0.457]: Relative Flow (-0.93 -> -0.234), Trend Momentum (-0.88 -> -0.220), Volume Confirmation (-0.96 -> -0.143) |
| AMBUJACEM.NS  | SELL   | 2026-10-07   | 2026-11-05  |  -5066.39 | STOP_LOSS_GAP | SELL [Moderate, Score -0.446]: Trend Momentum (-0.90 -> -0.225), Relative Flow (-0.89 -> -0.223), Mean Reversion (+0.77 -> +0.115)      |
| INDUSINDBK.NS | SELL   | 2026-10-13   | 2026-11-05  |  -3990.11 | STOP_LOSS     | SELL [Moderate, Score -0.483]: Relative Flow (-0.97 -> -0.242), Trend Momentum (-0.95 -> -0.237), Volume Confirmation (-0.89 -> -0.133) |
| SHRIRAMFIN.NS | SELL   | 2026-11-03   | 2026-11-05  |  -4995.71 | STOP_LOSS_GAP | SELL [Moderate, Score -0.416]: Relative Flow (-0.98 -> -0.246), Trend Momentum (-0.89 -> -0.223), Mean Reversion (+0.49 -> +0.074)      |
| SIEMENS.NS    | SELL   | 2026-11-03   | 2026-11-09  |  -4953.48 | STOP_LOSS_GAP | SELL [Moderate, Score -0.412]: Trend Momentum (-0.91 -> -0.229), Relative Flow (-0.73 -> -0.182), Volume Confirmation (-0.58 -> -0.087) |
| AUBANK.NS     | SELL   | 2026-11-05   | 2026-11-11  |  -3744.8  | STOP_LOSS     | SELL [Moderate, Score -0.417]: Trend Momentum (-0.94 -> -0.236), Relative Flow (-0.89 -> -0.221), Mean Reversion (+0.61 -> +0.091)      |
| IDFCFIRSTB.NS | SELL   | 2026-11-05   | 2026-11-11  |  -3744.09 | STOP_LOSS     | SELL [Moderate, Score -0.307]: Trend Momentum (-0.86 -> -0.216), Relative Flow (-0.35 -> -0.087), Volume Confirmation (-0.48 -> -0.072) |
| SHRIRAMFIN.NS | SELL   | 2026-11-05   | 2026-11-12  |  -3729.34 | STOP_LOSS     | SELL [Moderate, Score -0.355]: Trend Momentum (-0.80 -> -0.199), Relative Flow (-0.65 -> -0.164), Mean Reversion (+0.10 -> +0.015)      |
| NESTLEIND.NS  | SELL   | 2026-11-05   | 2026-11-23  |  -3795.74 | STOP_LOSS_GAP | SELL [Moderate, Score -0.308]: Trend Momentum (-0.84 -> -0.210), Relative Flow (-0.58 -> -0.144), Mean Reversion (+0.43 -> +0.064)      |
| MARUTI.NS     | BUY    | 2026-11-23   | 2026-12-02  |  -3661.19 | STOP_LOSS     | BUY [Moderate, Score +0.470]: Relative Flow (+0.99 -> +0.248), Trend Momentum (+0.90 -> +0.225), Mean Reversion (-0.93 -> -0.139)       |