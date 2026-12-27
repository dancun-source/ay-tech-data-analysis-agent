# Demo Video Script (~3:30) — AY TECH From-Scratch Data Analysis Agent

Record in VS Code terminal + browser (OBS / Windows Game Bar `Win+Alt+R`). Keep this file beside you while recording.

---

## 0:00–0:25 — Hook & Problem
**Show:** `sample_sales.csv` open for 3 seconds, then VS Code with `agent.py`.

> "Every week, businesses export messy CSVs and spend hours turning them into charts and reports. I built a data analysis and automated reporting agent **completely from scratch** — no LangChain, no LangGraph, no agent framework — that turns plain English into a certified, stampable PDF."

**On screen:** `README.md` architecture block.

---

## 0:25–0:55 — What's Inside (the from-scratch pieces)
**Show:** scroll briefly through `agent.py` (don't read code line by line).

> "There are three parts I wrote by hand: a direct Gemini REST client with model fallback and retries; a Thought–Action–Observation tool loop with seven tools; and grounding checks that reject a final answer unless the required tools actually ran — so no fabricated numbers. There's also persistent memory for follow-up questions, and a distressed ink stamp rendered with PIL and NumPy."

---

## 0:55–1:45 — Live Real Data Demo
**Run:**
```cmd
python agent.py "Fetch 3 months of real AAPL stock data from Yahoo Finance, compute highest close, lowest close, average volume and total percentage change, save a line chart of Close price, and write a markdown report"
```

> "Watch the loop: it fetches **live Yahoo Finance** data, runs real pandas code on the exact 64 rows, plots the Close price, and writes a markdown report. Highest close 358.54, lowest 326.57, average volume about 44 million, change plus 1.35 percent — all observed, none guessed."

**Show:** generated `agent_outputs\*.png` chart in Explorer / preview.

---

## 1:45–2:20 — Follow-Up Memory
**Run:**
```cmd
python agent.py --interactive
```
Then type:
```
What was the highest close?
export pdf
exit
```

> "Now I ask a follow-up without repeating any context. It answers in **one iteration**, straight from conversation memory: 358.54 dollars, exact figure preserved. Typing `export pdf` builds the downloadable document."

**Show:** `agent_outputs\analysis_report.pdf` — flip to the last page.

---

## 2:20–2:55 — The Stamped PDF (the product)
**Show:** Certification & Stamp page in browser preview.

> "Here's why this is a deliverable, not just a chart: a multi-page PDF with text, charts, a realistic distressed **AY TECH** ink seal, and a fillable 'Reviewer Stamp / Sign Here' box. Click inside and type your signature — it's a real AcroForm field. AI drafts, a human certifies."

---

## 2:55–3:30 — Scaling to Clients (Impact)
**Run:**
```cmd
python agent.py --batch clients_example.json --redact
```
**Show:** `clients\northstar\northstar_revenue_report.pdf` and `clients\ay_cafe\cafe_sales_report.pdf`.

> "One command serves a whole client roster. Each client gets their own folder, their own conversation memory, PII columns stripped before any API call, and **their own brand on the stamp** — Northstar Retail, Bluebird Cafe. That turns a capstone into a service: a free sample audit for prospects, then weekly branded reporting."

**Close:**
> "Everything is in one Python file, built line by line from scratch. Link to the code and writeup is below. Thanks for watching."

---

## Recording Checklist
- [ ] Set terminal font size large enough to read at 1080p
- [ ] Close unrelated tabs/notifications
- [ ] Have `agent_outputs\analysis_report.pdf` ready to preview
- [ ] Test `--batch` once before hitting record (avoids live-model timing surprises)
- [ ] Add end card: repo link + "AY TECH — From-Scratch Data Analysis Agent"
- [ ] Upload video + `CAPSTONE_WRITEUP.md` + `README.md` + code link to Kaggle before **Mon July 6, 2026, 11:59 PM PT**
