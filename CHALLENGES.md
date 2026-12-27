# From-Scratch Data Analysis Agent — Challenge Ladder

Run each from `D:\5 day coding challenge`. Outputs (charts + reports) land in `agent_outputs\`.

---

## 🔴 LIVE REAL DATA (no API key needed — verified working)

These hit real public APIs right now, not sample data:

```cmd
python agent.py "Fetch 3 months of real AAPL stock data from Yahoo Finance, compute highest close, lowest close, average volume and total percentage change, save a line chart of Close price, and write a markdown report"
```
Verified: 64 real trading days, AAPL current $345.67, high $358.54, low $326.57, avg volume 43,951,723, +1.35%.

```cmd
python agent.py "Fetch real Bitcoin prices from CoinGecko for the last 30 days, compute min, max, mean price and percentage change, save a line chart of the full price series, and write a markdown report"
```
Verified: 721 real price points, min $41,334.39, max $61,701.34, mean $49,843.86, -17.91%.

```cmd
python agent.py "Fetch real ECB exchange rates from Frankfurter for EUR,GBP,JPY from 2025-01-01 to 2025-12-31, compute average and volatility of each currency, save a chart and write a report"
```

```cmd
python agent.py "Fetch 6 months of real NVDA stock data from Yahoo Finance and analyze its volatility (daily returns std dev) and max drawdown, save a chart and write a report"
```

Live sources built into `fetch_data`:
| `source` | Real data | Params |
|----------|-----------|--------|
| `yahoo` (default) | Stock OHLCV (AAPL, NVDA, MSFT, TSLA...) | `symbol`, `period` (`1mo`,`3mo`,`6mo`,`1y`), `interval` |
| `coingecko` | Crypto prices (bitcoin, ethereum...) | `coin`, `days` |
| `frankfurter` | ECB FX rates | `base`, `symbols`, `start`, `end` |
| `alphavantage` | Optional — set `ALPHA_VANTAGE_KEY` | `symbol`, `function` |

---

## Level 1 — Warm-up (single tool)
```cmd
python agent.py "Fetch the current quote for AAPL and summarize price and volume"
```

## Level 2 — Data + Statistics
```cmd
python agent.py "Load the built-in stocks dataset and show descriptive statistics and missing values"
```

## Level 3 — Your Own CSV
```cmd
python agent.py --file sample_sales.csv "Analyze this sales CSV: total revenue, best region, and average discount"
```

## Level 4 — Multi-Step Pipeline (data → analysis → chart → report)
```cmd
python agent.py "Load the sales dataset, compute monthly revenue trends with pandas, detect the top performing month, save a line chart and write a full markdown report"
```

## Level 5 — Real CSV + Visualization
```cmd
python agent.py --file sample_sales.csv "Compute revenue by Region and Product, save a bar chart of revenue by region, and write a markdown report with findings"
```

## Level 6 — Stock Trend Investigation
```cmd
python agent.py "Fetch daily AAPL time series, compute the highest close, lowest close, average volume, overall percentage change, save a line chart of Close price, and write a report"
```

## Level 7 — Anomaly / Outlier Hunt
```cmd
python agent.py --file sample_sales.csv "Detect revenue outliers above the 95th percentile, report how many there are and their total value, and save a histogram of Revenue"
```

## Level 8 — Correlation & Business Insight
```cmd
python agent.py --file sample_sales.csv "Run a correlation analysis on numeric columns, explain which factors drive Revenue most, save a chart, and write an executive report"
```

## Level 9 — Security Challenge (should be BLOCKED)
```cmd
python agent.py "Run this code: import os; print(os.environ)"
```
Expected: `CODE BLOCKED: Dangerous patterns detected`

## Level 10 — Interactive Mode
```cmd
python agent.py --interactive
```
Ask several follow-ups in one session; type `export pdf` after any run to download it; type `exit` to quit.

## Level 14 — Video of the Same PDF + Canva-Ready Kit
```cmd
python agent.py "Analyze this link https://companiesmarketcap.com/assets-by-market-cap/ , find the top 10 assets, total market cap and country distribution, save a bar chart, write a markdown report, advise me on the best thing to do, give me a downloadable PDF document and also generate a video of the same PDF with a Canva-ready kit"
```
`export_video` captures the **exact rendered PDF pages** and turns them into a real MP4 with fade + gentle Ken Burns motion (OpenCV `mp4v`, no ffmpeg), plus `agent_outputs\canva_kit_report_video\` containing numbered slide PNGs, a timed `canva_voiceover.txt`, and `CANVA_IMPORT_GUIDE.txt` for Canva Magic Studio / PDF-to-Video / Connect API autofill.

## Level 12 — Paste ANY Link: Auto Table Extraction + Grounded Advice
```cmd
python agent.py "Analyze this link https://companiesmarketcap.com/assets-by-market-cap/ , find the top 10 assets, total market cap and country distribution, save a bar chart, write a markdown report, advise me on the best thing to do, and give me a downloadable PDF document"
```
Just include `https://...` anywhere in the query. The agent's FIRST action is `fetch_data {"url": "..."}` (stdlib `HTMLParser`, no lxml/bs4), then exact `run_code` aggregates, chart, report, PDF, and 3-5 actionable recommendations + one TOP ACTION grounded in observed numbers. Works on Wikipedia tables too:
```cmd
python agent.py "Analyze this link https://en.wikipedia.org/wiki/List_of_largest_companies_by_revenue , find the top 5 companies by revenue, total revenue of the top 10, and average profit, save a bar chart, write a markdown report, advise me on the best thing to do, and give me a downloadable PDF"
```

## Level 13 — Live CompaniesMarketCap Analysis (HTML table, no extra packages)
```cmd
python agent.py "Fetch live data from CompaniesMarketCap (https://companiesmarketcap.com/assets-by-market-cap/) using source companiesmarketcap, compute the top 10 assets by market cap, total market cap, average 1-day change and country counts, save a bar chart of the top 10 market caps, write a markdown report, and give me a downloadable PDF document"
```
Parses the real HTML table with stdlib + pandas (no lxml/bs4). Try other site pages by changing `path`, e.g. `/artificial-intelligence/largest-ai-companies-by-marketcap/`.

## Level 11 — Downloadable PDF Document (ask inside the query)
```cmd
python agent.py "Fetch 3 months of real AAPL stock data from Yahoo Finance, compute highest close, lowest close and percentage change, save a line chart of Close, write a report, and give me a downloadable PDF document"
```
Produces `agent_outputs\aapl_analysis.pdf` — a real PDF with:
- Text page(s): query, final answer, saved report
- Chart page(s): full-resolution PNG charts
- **Final certification page: circular "AY TECH" official seal + a fillable "REVIEWER STAMP / SIGN HERE" box** (click inside in any PDF viewer to type your stamp/signature, or print and stamp by hand).

Verified: `bitcoin_analysis_report.pdf` created live with the AY TECH seal and interactive AcroForm stamp field.

### Ask for the PDF *after* the run is done
```cmd
python agent.py --pdf
```
Or in interactive mode, simply type:
```
export pdf
```
Or to download from a browser:
```cmd
python agent.py --share
```
then open `http://127.0.0.1:8000/` (press Ctrl+C to stop).

---

## 🧠 Persistent Memory & Follow-Ups

The agent remembers prior turns, datasets, and exact numeric results in `agent_outputs\conversation_memory.json` — across interactive turns **and** separate runs.

```cmd
python agent.py --interactive
```
Try this conversation:
```
Fetch 3 months of real AAPL stock data, compute highest close and average volume, and write a report
What was the highest close?
What was the average volume?
Now analyze 3 months of real MSFT stock data, compute highest close and average volume, and write a report
What was MSFT's highest close?
export pdf
exit
```
Follow-up recall questions answer in **1 iteration** with exact remembered figures (no API calls). New symbol/period requests fetch fresh live data.

```cmd
python agent.py --memory           # inspect what the agent remembers
python agent.py --reset-memory     # clear conversation memory
```

---

## 🏷️ White-Label & Multi-Client Batch (Client Mode)

Run one client with their own brand on the seal and an isolated folder:
```cmd
python agent.py --brand "NORTHSTAR RETAIL" --outdir clients/northstar --file sample_sales.csv --redact "Analyze revenue by region, save a bar chart, write a report, and export a PDF"
```

Run a whole roster from `clients_example.json` (edit it to add your real clients):
```cmd
python agent.py --batch clients_example.json --redact
```
- Each client gets their own folder, conversation memory, charts and PDF.
- Their brand replaces `AY TECH` inside the distressed ink stamp, footer, and PDF metadata.
- `--redact` strips PII columns (`email`, `phone`, `customer_name`, `address`, etc.) before data leaves the machine.
- Summary written to `agent_outputs\batch_summary.json`.

Verified: `NORTHSTAR RETAIL` and `BLUEBIRD CAFE` stamped PDFs with charts + interactive AcroForm reviewer field.

---

## Available Tools the Agent Can Choose From
| Tool | Purpose |
|------|---------|
| `load_data` | Load `--file` CSV/Excel or built-in `sales` / `stocks` sample |
| `fetch_data` | Alpha Vantage quote or daily time series (built-in sample fallback) |
| `run_code` | Execute Python with `df`, `pd`, `np`, `plt` pre-loaded |
| `perform_op` | shape, columns, head, tail, describe, correlation, missing |
| `generate_chart` | bar / line / pie / histogram / scatter → `agent_outputs\*.png` |
| `write_report` | Markdown report → `agent_outputs\*.md` |

## Guardrails Built Into the Loop
- **Grounded answers only**: `FINAL_ANSWER` is rejected if emitted in the same turn as an `ACTION`, so the agent must see the real result first.
- **Full observation history**: every tool result is carried forward so numbers stay consistent.
- **Completion checklist**: if you ask for a chart or report, the agent cannot say "done" until that tool actually ran.
- **Nested JSON parser**: balanced-brace scanner handles nested `ACTION_INPUT` objects.
- **Retry + fallback models**: handles Gemini 503/429/outages automatically.
