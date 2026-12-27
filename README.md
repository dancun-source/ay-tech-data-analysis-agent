# AY TECH — From-Scratch Data Analysis & Automated Reporting Agent

A **zero-framework** AI agent (no LangChain, no LangGraph, no agent SDK) that turns plain-English questions, CSV files, and **live real-world APIs** into charts, markdown reports, and **downloadable, certified, fillable PDF documents** with a realistic distressed rubber stamp.

Built from scratch for the *5-Day AI Agents: Intensive Vibe Coding Course With Google* capstone (Option 6).

---

## Quick Start (Windows / VS Code)

```cmd
cd "D:\5 day coding challenge"
pip install requests pandas numpy matplotlib Pillow
python agent.py "Analyze AAPL stock trends"
```

Your Gemini API key is read from a local `.env` file (gitignored) or the `GEMINI_API_KEY` environment variable:

```cmd
copy .env.example .env
```
then paste your key into `.env`:
```
GEMINI_API_KEY=YOUR_KEY_HERE
```
Get a free key at https://ai.google.dev/. **Never commit `.env`.**

### Core commands

| Command | What it does |
|---------|--------------|
| `python agent.py "query"` | Single analysis run |
| `python agent.py --file sales.csv "query"` | Analyze your own CSV |
| `python agent.py --interactive` | Multi-turn chat with persistent memory; type `export pdf` |
| `python agent.py --pdf` | Regenerate the stamped PDF from the last run |
| `python agent.py "Analyze <URL> ... give me a PDF and a video of the same PDF with a Canva-ready kit"` | Link → analysis + advice → stamped PDF → animated MP4 + Canva slide/voiceover kit |
| `python agent.py --share` | Browser download server at `http://127.0.0.1:8000/` |
| `python agent.py --memory` / `--reset-memory` | Inspect / clear conversation memory |
| `python agent.py --brand "ACME" --outdir clients/acme --file sales.csv "query"` | White-label single client |
| `python agent.py --batch clients_example.json --redact` | Run a whole client roster with PII stripping |
| `python agent.py --max-iterations 12 "query"` | More tool-loop steps |

### Live free data sources (no API key)
- **Yahoo Finance** — real stock history (`source: yahoo`, `symbol: AAPL`, `period: 3mo`)
- **CoinGecko** — real crypto history (`source: coingecko`, `coin: bitcoin`, `days: 30`)
- **Frankfurter / ECB** — real FX rates (`source: frankfurter`, `base: USD`, `symbols: EUR,GBP`, `start`, `end`)
- **ANY URL** — paste a link into your query and the agent auto-extracts the main HTML table / CSV / JSON via `fetch_data {"url": "..."}` (stdlib `HTMLParser`, no lxml/bs4), analyzes it, and gives grounded recommendations
- **CompaniesMarketCap** — live ranked table of top assets (gold, silver, Bitcoin, ETFs, companies): (`source: companiesmarketcap`, `path: "/assets-by-market-cap/"`, `limit: 100`). Other site pages work via `path`, e.g. `/artificial-intelligence/largest-ai-companies-by-marketcap/`
- **Alpha Vantage** — optional, set `ALPHA_VANTAGE_KEY` in `agent.py`

---

## Architecture (every line written by hand)

```
User query (plain English)
        │
        ▼
┌──────────────────────────────────────────────────────────┐
│  GeminiRESTModel  (requests → generateContent REST API)  │
│  fallback model chain + 429/5xx retry backoff            │
└──────────────────────────────────────────────────────────┘
        │  THOUGHT / ACTION / ACTION_INPUT
        ▼
┌──────────────────────────────────────────────────────────┐
│  Tool Dispatcher  (8 tools, sandboxed run_code)           │
│  load_data · fetch_data · run_code · perform_op           │
│  generate_chart · write_report · export_pdf · export_video │
└──────────────────────────────────────────────────────────┘
        │  OBSERVATION (exact numbers, never raw DataFrame)
        ▼
   Grounding checks + _required_tools checklist
        │  loop up to max_iterations
        ▼
   FINAL_ANSWER → save_session + update_memory
        │
        ▼
   export_pdf: text pages + chart pages + CERTIFICATION page
               (distressed AY TECH / white-label ink seal +
                AcroForm fillable "Reviewer Stamp / Sign Here")
        │
        ▼
   export_video: same exact PDF pages -> animated MP4 (OpenCV)
                 + Canva-ready kit (slide PNGs, voiceover, import guide)
```

Key from-scratch pieces in `agent.py`:
- `_extract_json_object()` — balanced-brace JSON parser handling nested/inline JSON
- `parse_agent_response()` — prefers inline `ACTION: tool {json}` when `ACTION_INPUT: {}` is empty
- `_required_tools()` + `_is_memory_recall()` — grounding checklist that still allows pure memory follow-ups
- `execute_code_safely()` — restricted `pd`/`np`/`plt`/`df` sandbox
- `make_ay_tech_stamp_image()` — PIL/NumPy distressed rubber stamp with curved arc glyphs, wobbly rings, ink dropout, smudge and tilt
- `_add_fillable_stamp_field()` — incremental PDF update injecting a real `/AcroForm /Widget /FT /Tx` field

---

## Client / White-Label Mode

Create a roster in `clients.json`:

```json
{
  "clients": [
    {
      "brand": "NORTHSTAR RETAIL",
      "file": "sample_sales.csv",
      "outdir": "clients/northstar",
      "query": "Analyze revenue by region, save a bar chart and write a report",
      "pdf": "northstar_revenue_report.pdf",
      "title": "Northstar Retail - Revenue Analysis"
    }
  ]
}
```

```cmd
python agent.py --batch clients.json --redact
```

Each client gets an isolated folder, its own conversation memory, its own stamped PDF (with **their brand** in the seal), and `--redact` strips PII columns (`email`, `phone`, `customer_name`, `address`, etc.) before data ever leaves the machine.

---

## File Map

| File | Purpose |
|------|---------|
| `agent.py` | Entire from-scratch agent (~1,500 lines) |
| `sample_sales.csv` | 181-row realistic sales dataset |
| `clients_example.json` | Two-client white-label batch roster |
| `CHALLENGES.md` | 11-level challenge ladder + client workflows |
| `CAPSTONE_WRITEUP.md` | Kaggle-ready project writeup |
| `VIDEO_SCRIPT.md` | Narrated demo video script + recording checklist |
| `agent_outputs\`, `clients\`, `client_cafe_sales.csv` | Generated locally at runtime (gitignored) |

---

## Reproducibility Note

LLM output is non-deterministic (`temperature: 0.1`), but all numeric results come from live APIs or deterministic pandas code observed inside the tool loop. No inventing numbers: `FINAL_ANSWER` is blocked unless the required tools actually ran.

## Code Link

> **Code repository:** https://github.com/dancun-source/ay-tech-data-analysis-agent
