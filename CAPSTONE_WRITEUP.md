# Capstone Writeup — AY TECH: From-Scratch Data Analysis & Automated Reporting Agent

**Competition:** 5-Day AI Agents: Intensive Vibe Coding Course With Google (Option 6 — Data Analysis & Automated Reporting Agent)
**Author:** AY TECH
**Stack:** Python 3.14 · `requests` · `pandas` · `numpy` · `matplotlib` · `Pillow` · Gemini REST API
**Frameworks:** **None** — no LangChain, no LangGraph, no agent SDK, no `google-generativeai`.

---

## 1. Problem

Small businesses, analysts, and consultants drown in raw CSV exports and spend hours each week building the same charts and summary reports. Existing "AI reporting" tools are either black-box SaaS subscriptions or require heavyweight frameworks that hide how the agent actually thinks.

**Goal:** build a transparent, understandable, from-scratch agent that:
1. Understands a plain-English analytics request,
2. Loads a user file **or fetches real live market/FX data**,
3. Chooses and runs Python/pandas tools iteratively until the question is answered,
4. Produces charts, a markdown report, and a **downloadable, certified PDF with a reviewer stamp**,
5. Remembers prior turns for natural follow-up questions,
6. Can be white-labeled to serve multiple clients from one command.

---

## 2. Architecture & Design Decisions

### Direct Gemini REST client
Instead of the `google-generativeai` SDK (which had Python 3.14 compatibility issues), `GeminiRESTModel` posts directly to `generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` using `requests`, with:
- a fallback model chain (`gemini-3.5-flash-lite` → `gemini-3.5-flash` → `gemini-flash-latest` → `gemini-3.1-flash-lite`),
- exponential backoff (1s / 2s / 4s) on 429/5xx,
- `temperature: 0.1` for grounded numeric work.

### Thought / Action / Observation loop
The model must emit exactly one of two formats per turn:

```
THOUGHT: [reasoning]
ACTION: [one tool name]
ACTION_INPUT: [JSON object]
```
or, when finished:
```
THOUGHT: [summary]
FINAL_ANSWER: [answer using ONLY observed numbers]
```

The loop runs up to `--max-iterations` (default 8), carrying **all prior observations** in the prompt so later steps see exact figures.

### Seven hand-written tools
| Tool | Responsibility |
|------|----------------|
| `load_data` | CSV/Excel load, optional PII column redaction, or deterministic built-in datasets |
| `fetch_data` | Live no-key APIs: Yahoo Finance, CoinGecko, Frankfurter/ECB, optional Alpha Vantage |
| `run_code` | Restricted `pd` / `np` / `plt` / `df` sandbox for exact aggregations |
| `perform_op` | Fast pandas ops (`shape`, `columns`, `head`, `describe`, `correlation`, `missing`) |
| `generate_chart` | PNG charts from explicit arrays or full DataFrame columns (with category aggregation) |
| `write_report` | Markdown report with findings + conclusions |
| `export_pdf` | Multi-page PDF: text pages, chart pages, certification/stamp page |

### Grounding guardrails (why it doesn't hallucinate)
- **No raw DataFrame to the LLM.** Only previews, metadata, and numeric summaries leave `fetch_data`/`load_data`.
- **Balanced-brace JSON parser** (`_extract_json_object`) handles nested objects and inline JSON after `ACTION:`.
- **`FINAL_ANSWER` is rejected if `ACTION` appears in the same response.**
- **`_required_tools()` checklist** maps query intent to tools that must actually execute (`analyze` → `run_code`, `chart` → `generate_chart`, `report` → `write_report`, `pdf` → `export_pdf`), blocking premature answers.
- **`_is_memory_recall()`** exempts pure follow-up questions ("What was the highest close?") from the checklist so they answer from memory in 1 iteration with zero API calls.

### Persistent memory
`agent_outputs/conversation_memory.json` stores the last 10 turns, the last dataset identity, and symbol-tagged exact numeric results (`[AAPL] Max Close: 358.5400085449219`). In `--batch`, each client gets an isolated memory file so data never crosses tenants.

### Realistic stamped PDF (from scratch)
`make_ay_tech_stamp_image()` renders a distressed ink seal with PIL + NumPy:
- curved arc glyphs individually rotated along circular paths,
- sinusoidal "wobbly" hand-stamped rings,
- organic coarse+fine ink dropout, uneven pressure gradient, slight color jitter, blur/smudge, and −11° tilt,
- center brand (`AY TECH` by default, or any `--brand`), `VERIFIED`, date, star ornaments.

`_add_fillable_stamp_field()` then performs an **incremental PDF update** injecting a real `/AcroForm /Widget /FT /Tx` text field inside the dashed "REVIEWER STAMP / SIGN HERE" box — so a human can type/sign digitally or print and stamp by hand. No PDF library required.

---

## 3. Verified Real-Data Results

All figures below came from **live APIs**, not synthetic samples:

| Source | Query | Exact Results |
|--------|-------|---------------|
| Yahoo Finance (AAPL, 3mo, 64 days) | High / Low / Avg Volume / % change | High **$358.54**, Low **$326.57**, Avg Vol **43,951,723**, **+1.35%** ($341.07 → $345.67) |
| Yahoo Finance (MSFT, 3mo) | High / Avg Volume | High **$555.80**, Avg Vol **26,008,765.63** |
| CoinGecko (Bitcoin, 30d, 721 points) | Min / Max / Mean / % change | **$41,334.39** / **$61,701.34** / **$49,843.86**, **−17.91%** |
| CoinGecko (Bitcoin, 7d, 168 points) | Min / Max / Mean | **$44,670.51** / **$50,412.06** / **$47,338.55** |
| Frankfurter / ECB (256 rows) | EUR / GBP / JPY mean & std | EUR **0.887 / 0.0404**, GBP **0.7593 / 0.0236**, JPY **149.6839 / 4.4821** (exact match to raw ECB data) |
| CompaniesMarketCap (`/assets-by-market-cap/`, 100 live rows) | Top assets, total cap, avg 1d change | Gold **$25,355.21B**, Apple **$5,023.34B**, Alphabet **$3,555.43B**, Microsoft **$3,465.29B**, NVIDIA **$3,403.92B**; Top-100 total **$93,909.55B**, avg 1d change **+0.66%**, USA **58** assets |
| Wikipedia (`List_of_largest_companies_by_revenue`, 50 rows) | Any-link auto-extract + advice | Amazon **$717.0B**, Walmart **$713.0B**, State Grid **$555.0B**, Top-10 total **$4,905.0B**, avg profit **$27.89B**; 4 grounded recommendations + TOP ACTION |
| `sample_sales.csv` (181 × 7) | Revenue by region | West **168,239.74**, North **155,924.56**, South **135,464.89**, East **95,306.33** |

### Memory follow-up test (real conversation)
1. `Fetch 3 months of real AAPL... highest close, average volume, write report` → 4 iterations, live fetch.
2. `What was the highest close?` → **1 iteration**, from memory: **358.54 USD**.
3. `What was the average volume?` → **1 iteration**, from memory: **43,951,723.44 shares**.
4. `Now analyze 3 months of real MSFT...` → fresh live fetch: high **555.80**.
5. Separate process: `python agent.py "What was MSFT's highest close?"` → **1 iteration**, from memory: **555.80 USD**.

### White-label batch test
`python agent.py --batch clients_example.json --redact` produced **2/2 PDFs**:
- `clients/northstar/northstar_revenue_report.pdf` — **NORTHSTAR RETAIL** seal, 3 pages, chart + AcroForm.
- `clients/ay_cafe/cafe_sales_report.pdf` — **BLUEBIRD CAFE** seal, 3 pages, chart + AcroForm; PII columns `Customer_Email`, `Phone` stripped before loading.

---

## 4. Challenges & Fixes

| Challenge | Fix |
|-----------|-----|
| `google-generativeai` SDK incompatible with Python 3.14 | Wrote a direct REST client with model fallback + retry |
| Model emits inline JSON on `ACTION:` plus empty `ACTION_INPUT: {}` | Parser now prefers inline JSON when `ACTION_INPUT` is empty |
| Recall question containing "average" forced to run tools | `_is_memory_recall()` bypasses the checklist for pure follow-ups |
| `generate_chart` failed on top-level `column` / repeated labels | Accept top-level `column`, aggregate duplicate categories |
| Clean vector circle looked like a logo, not a stamp | Distressed PIL/NumPy ink stamp with curved arc glyphs |
| Client CSVs could contain personal data | `--redact` drops PII columns on load before any API call |
| Cross-client data leakage in batch mode | Per-client output folder + per-client memory reset |

---

## 5. Impact & Business Model

The stamped PDF is the product: it converts raw data into an **official, signable deliverable**. That makes the agent sellable to Shopify sellers, bookkeepers, agencies (white-label), property managers, and advisors:

- **Free Sample Audit** → prospect sends one CSV, gets a free certified PDF in 24h (lead magnet).
- **Starter $99/mo** → weekly 1-source report.
- **Growth $299/mo** → custom KPIs + their own brand on the stamp.
- **Agency $799+/mo** → multi-client `--batch` roster, PII redaction, recurring scheduled delivery.

Human-in-the-loop is positioned as a feature: **AI drafts, a human certifies** via the fillable reviewer stamp field.

---

## 6. How to Reproduce

```cmd
cd "D:\5 day coding challenge"
pip install requests pandas numpy matplotlib Pillow
python agent.py "Fetch 3 months of real AAPL stock data from Yahoo Finance, compute highest close, lowest close, average volume and total percentage change, save a line chart of Close price, and write a markdown report"
python agent.py --pdf
python agent.py --interactive
python agent.py --batch clients_example.json --redact
```

See `README.md` for the full command table and `VIDEO_SCRIPT.md` for the demo walkthrough.
