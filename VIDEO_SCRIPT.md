# Demo Video Script (~3:30) — AY TECH Link-Driven Data Analysis Agent

Record in VS Code terminal + browser preview (OBS / Windows Game Bar `Win+Alt+R`). Keep this file beside you while recording. Every command and figure below has been live-verified.

---

## 0:00–0:20 — Hook: Give It a Link
**Show:** Browser on `https://companiesmarketcap.com/assets-by-market-cap/`, then switch to VS Code terminal.

> "Give this agent **any link** and it reads the table, computes exact numbers, tells you the best thing to do, and hands you a stamped PDF. Built completely from scratch — no LangChain, no LangGraph, no agent framework."

**On screen:** `README.md` architecture block (2 seconds).

---

## 0:20–0:45 — What's Inside (the from-scratch pieces)
**Show:** Scroll briefly through `agent.py` (don't read line by line).

> "Four hand-written pieces: a direct Gemini REST client with model fallback and retries; a Thought–Action–Observation loop with seven tools; a tiny stdlib `HTMLParser` that turns any HTML table, CSV or JSON link into a pandas DataFrame; and grounding checks that reject a final answer unless the required tools actually ran — plus persistent memory and a distressed ink stamp rendered with PIL and NumPy."

---

## 0:45–1:50 — MAIN DEMO: One Link → Analysis + Advice + PDF
**Run:**
```cmd
python agent.py "Analyze this link https://companiesmarketcap.com/assets-by-market-cap/ , find the top 10 assets, total market cap and country distribution, save a bar chart, write a markdown report, advise me on the best thing to do, and give me a downloadable PDF document"
```

**Pause on these moments in the terminal:**
1. `ITERATION 1` → `ACTION: fetch_data` with `{"url": "https://companiesmarketcap.com/assets-by-market-cap/"}` — the URL hint forces the link to be loaded **first**.
2. `ITERATION 2/3` → `ACTION: run_code` producing exact aggregates over **100 live rows**.
3. `generate_chart` → `write_report` → `export_pdf`.
4. `FINAL RESULT` → the grounded recommendations and **TOP ACTION**.

> "Notice the first action is the link itself — 100 live assets parsed straight from the HTML table, no scraping library. Gold 25,355 billion, Apple 5,023 billion, Alphabet 3,555 billion, Microsoft 3,465 billion, NVIDIA 3,403 billion. Total 93,909.55 billion, average one-day change plus 0.66 percent, 58 US assets. And it doesn't stop at numbers: it gives four concrete recommendations and one clear TOP ACTION — diversify across hard assets and mega-cap tech rather than concentrating — each tied to observed figures. Chart, markdown report, and PDF all created automatically."

**Show:** `agent_outputs\top10_market_cap.png`, then `companies_market_cap_analysis.pdf`.

---

## 1:50–2:20 — Any Link Works + Memory Follow-Up
**Show:** `agent_outputs\revenue_analysis_report.pdf` (pre-generated from the Wikipedia run) for 5 seconds.

> "It's not hard-coded to one site. Point it at Wikipedia's largest companies by revenue and the same loop extracts 50 rows: Amazon 717 billion, Walmart 713 billion, top-10 total 4,905 billion, average profit 27.89 billion — with its own recommendations."

**Run:**
```cmd
python agent.py "What was the total market cap of all 100 assets?"
```

> "And follow-ups need no context repeated: one iteration, straight from persistent conversation memory — 93,909.55 billion."

---

## 2:20–2:50 — The Stamped PDF (the product)
**Show:** Certification & Stamp page in browser preview.

> "Here's why this is a deliverable, not just a chart: a multi-page PDF with text, charts, a realistic distressed **AY TECH** ink seal, and a fillable 'Reviewer Stamp / Sign Here' box. Click inside and type your signature — it's a real AcroForm field. AI drafts, a human certifies. And one more tool turns these exact PDF pages into an MP4 video plus a Canva-ready slide and voiceover kit — so the same report becomes a shareable client video."

---

## 2:50–3:25 — Scaling to Clients (Impact)
**Run:**
```cmd
python agent.py --batch clients_example.json --redact
```
**Show:** `clients\northstar\northstar_revenue_report.pdf` and `clients\ay_cafe\cafe_sales_report.pdf`.

> "One command serves a whole client roster. Each client gets their own folder, their own conversation memory, PII columns stripped before any API call, and **their own brand on the stamp** — Northstar Retail, Bluebird Cafe. That turns a capstone into a service: a free sample audit for prospects, then weekly branded reporting."

---

## 3:25–3:30 — Close
> "Everything is in one Python file, built line by line from scratch. Repo and writeup are below. Thanks for watching."

---

## Recording Checklist
- [ ] Confirm Gemini key is in `.env` (never commit it)
- [ ] Set terminal font large enough to read the JSON actions at 1080p
- [ ] Close unrelated tabs/notifications
- [ ] Pre-generate `agent_outputs\companies_market_cap_analysis.pdf` and `revenue_analysis_report.pdf` for instant preview
- [ ] Re-run `--batch` once before hitting record (avoids live-model timing surprises)
- [ ] Add end card: `https://github.com/dancun-source/ay-tech-data-analysis-agent` + "AY TECH — From-Scratch Data Analysis Agent"
- [ ] Upload video + `CAPSTONE_WRITEUP.md` + `README.md` + code link to Kaggle before **Mon July 6, 2026, 11:59 PM PT**
