#!/usr/bin/env python3
"""
From-Scratch Data Analysis Agent
Run in VS Code: python agent.py "your query here"
Optional:      python agent.py --file sales.csv "analyze revenue trends"
               python agent.py --interactive
               python agent.py --pdf                 (export last run as PDF)
               python agent.py --share               (serve downloads over HTTP)
               python agent.py --memory              (show conversation memory)
               python agent.py --reset-memory        (clear conversation memory)
               python agent.py --brand "ACME" --outdir clients/acme "analyze sales.csv"
               python agent.py --batch clients.json  (run a whole client roster)
"""

import os
import io
import re
import math
import html
import subprocess
import sys
from html.parser import HTMLParser
import json
import time
import textwrap
import contextlib
import requests
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw
from typing import Dict, Any, Optional, List

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv() -> None:
    """Load local .env (gitignored) so the API key never enters source control."""
    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

# Google AI Studio / Gemini API key (stored locally in .env, never committed)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "PASTE_YOUR_GEMINI_API_KEY_HERE")
GEMINI_MODEL = "gemini-3.5-flash-lite"
OUTPUT_DIR = os.path.join(BASE_DIR, "agent_outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)
BRAND_NAME = "AY TECH"          # --brand "CLIENT NAME" for white-label PDFs
REDACT_PII = False              # --redact drops customer PII columns on load

PII_COLUMNS = re.compile(
    r"(email|phone|mobile|address|street|city|zip|postal|ssn|social|"
    r"customer[_ ]?name|full[_ ]?name|first[_ ]?name|last[_ ]?name|card|iban|dob)", re.I
)


def set_output_dir(path: str) -> str:
    """Point all artifacts, memory, and PDFs for this run at a dedicated folder."""
    global OUTPUT_DIR
    OUTPUT_DIR = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return OUTPUT_DIR


def session_file() -> str:
    return os.path.join(OUTPUT_DIR, "last_run.json")


def memory_file() -> str:
    return os.path.join(OUTPUT_DIR, "conversation_memory.json")


# From-scratch Gemini REST client - no google-generativeai package needed
class GeminiRESTModel:
    """Calls Google's Gemini generateContent REST endpoint directly with retries."""

    FALLBACK_MODELS = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-flash-latest",
        "gemini-3.1-flash-lite",
    ]

    def __init__(self, api_key: str, model_name: str = GEMINI_MODEL):
        self.api_key = api_key
        self.model_name = model_name

    def _url(self, model_name: str) -> str:
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={self.api_key}"
        )

    def generate_content(self, prompt: str):
        class _Result:
            def __init__(self, text):
                self.text = text

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        }

        models = [self.model_name] + [m for m in self.FALLBACK_MODELS if m != self.model_name]
        last_error = None

        for model in models:
            for attempt in range(3):
                try:
                    resp = requests.post(self._url(model), json=payload, timeout=30)
                    if resp.status_code in (429, 500, 502, 503, 504):
                        wait = 2 ** attempt
                        print(f"  [Retry] {model} returned {resp.status_code}, waiting {wait}s...")
                        time.sleep(wait)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    self.model_name = model
                    return _Result(text)
                except Exception as e:
                    last_error = e
                    break  # Try next model on non-retryable errors

        return _Result(f"THOUGHT: Gemini API error.\nFINAL_ANSWER: LLM API error: {last_error}")


MODEL = GeminiRESTModel(GEMINI_API_KEY)
GEMINI_AVAILABLE = True


# ============================================================================
# 2. TOOL IMPLEMENTATIONS
# ============================================================================

# --- Tool 0: Load Dataset (CSV / built-in sample datasets) ---
def load_dataset(path: Optional[str] = None, sample: str = "sales") -> Dict[str, Any]:
    """
    Load a real CSV/Excel file, or generate a realistic built-in dataset.
    """
    if path and os.path.exists(path):
        try:
            df = pd.read_csv(path) if path.lower().endswith('.csv') else pd.read_excel(path)
            if REDACT_PII:
                dropped = [c for c in df.columns if PII_COLUMNS.search(str(c))]
                if dropped:
                    df = df.drop(columns=dropped)
                    print(f"  [Privacy] Redacted PII columns: {dropped}")
            return {
                "source": f"file: {path}",
                "shape": list(df.shape),
                "columns": list(df.columns),
                "dtypes": {k: str(v) for k, v in df.dtypes.items()},
                "preview": df.head(5).to_dict(orient="records"),
                "_df": df,
            }
        except Exception as e:
            return {"error": f"Could not load {path}: {e}"}

    # Built-in deterministic sample datasets (no API key needed)
    import numpy as np
    np.random.seed(42)

    if sample == "stocks":
        dates = pd.bdate_range("2025-01-02", periods=60)
        price = 185.0 + np.cumsum(np.random.normal(0.35, 2.2, len(dates)))
        rows = pd.DataFrame({
            "Date": dates.strftime("%Y-%m-%d"),
            "Open": np.round(price - np.random.uniform(0.2, 1.5, len(dates)), 2),
            "High": np.round(price + np.random.uniform(0.5, 2.5, len(dates)), 2),
            "Low": np.round(price - np.random.uniform(0.5, 2.5, len(dates)), 2),
            "Close": np.round(price, 2),
            "Volume": np.random.randint(40_000_000, 120_000_000, len(dates)),
        })
    else:
        # 12 months of daily sales across 3 regions
        dates = pd.date_range("2025-01-01", "2025-12-31", freq="D")
        regions = ["North", "South", "West"]
        rng = np.random.default_rng(42)
        rows = pd.DataFrame({
            "Date": dates.strftime("%Y-%m-%d"),
            "Region": rng.choice(regions, len(dates)),
            "Units": rng.integers(10, 100, len(dates)),
            "Unit_Price": rng.uniform(20, 80, len(dates)).round(2),
        })
        rows["Revenue"] = (rows["Units"] * rows["Unit_Price"]).round(2)

    return {
        "source": f"built-in sample dataset: {sample}",
        "shape": list(rows.shape),
        "columns": list(rows.columns),
        "dtypes": {k: str(v) for k, v in rows.dtypes.items()},
        "preview": rows.head(5).to_dict(orient="records"),
        "_df": rows,
    }


# --- Tool 1: LIVE API Fetch (real figures, no API key required) ---
# Optional Alpha Vantage key: https://www.alphavantage.com/
ALPHA_VANTAGE_KEY = "YOUR_ALPHA_VANTAGE_KEY_HERE"
HEADERS = {"User-Agent": "Mozilla/5.0 (DataAnalysisAgent/1.0)"}


def fetch_yahoo_chart(symbol: str = "AAPL", period: str = "3mo",
                      interval: str = "1d") -> Dict[str, Any]:
    """Real stock OHLCV data from Yahoo Finance public chart endpoint."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol.upper()}"
    resp = requests.get(url, params={"range": period, "interval": interval},
                        headers=HEADERS, timeout=20)
    resp.raise_for_status()
    chart = resp.json()["chart"]
    if chart.get("error") or not chart.get("result"):
        return {"error": f"Yahoo Finance: {chart.get('error') or 'no data for ' + symbol}"}
    result = chart["result"][0]
    meta = result["meta"]
    qs = result["indicators"]["quote"][0]
    timestamps = result.get("timestamp", [])
    rows = []
    for i, ts in enumerate(timestamps):
        close = qs.get("close", [None] * len(timestamps))[i]
        if close is None:
            continue
        rows.append({
            "Date": time.strftime("%Y-%m-%d", time.gmtime(ts)),
            "Open": qs["open"][i], "High": qs["high"][i],
            "Low": qs["low"][i], "Close": close, "Volume": qs["volume"][i],
        })
    return {
        "source": "Yahoo Finance (LIVE real market data)",
        "symbol": meta.get("symbol", symbol.upper()),
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName"),
        "period": period,
        "current_price": meta.get("regularMarketPrice"),
        "previous_close": meta.get("chartPreviousClose"),
        "count": len(rows),
        "columns": ["Date", "Open", "High", "Low", "Close", "Volume"],
        "rows": rows,
    }


def fetch_coingecko(coin: str = "bitcoin", days: int = 30) -> Dict[str, Any]:
    """Real crypto prices from CoinGecko public API."""
    resp = requests.get(
        f"https://api.coingecko.com/api/v3/coins/{coin}/market_chart",
        params={"vs_currency": "usd", "days": days}, headers=HEADERS, timeout=20,
    )
    resp.raise_for_status()
    prices = resp.json().get("prices", [])
    rows = [
        {"Date": time.strftime("%Y-%m-%d", time.gmtime(ts / 1000)), "Price_USD": round(p, 2)}
        for ts, p in prices
    ]
    return {
        "source": "CoinGecko (LIVE real crypto data)", "coin": coin,
        "count": len(rows), "columns": ["Date", "Price_USD"], "rows": rows,
    }


def fetch_frankfurter(base: str = "USD", symbols: str = "EUR,GBP,JPY",
                      start: str = "2025-01-01", end: str = "2025-12-31") -> Dict[str, Any]:
    """Real ECB foreign exchange rates from Frankfurter API."""
    resp = requests.get(
        f"https://api.frankfurter.dev/v1/{start}..{end}",
        params={"base": base.upper(), "symbols": symbols.upper()}, headers=HEADERS, timeout=20,
    )
    resp.raise_for_status()
    rates = resp.json().get("rates", {})
    rows = [{"Date": date, **vals} for date, vals in sorted(rates.items())]
    return {
        "source": "Frankfurter / ECB (LIVE real FX rates)", "base": base.upper(),
        "count": len(rows), "columns": ["Date"] + symbols.upper().split(","), "rows": rows,
    }


def fetch_companiesmarketcap(path: str = "/assets-by-market-cap/", limit: int = 100) -> Dict[str, Any]:
    """
    Parse the live CompaniesMarketCap HTML table using only stdlib + pandas
    (no lxml/bs4 needed). Default page ranks all assets including gold,
    silver, Bitcoin, ETFs and companies by market cap.
    """
    url = "https://companiesmarketcap.com" + (path if path.startswith("/") else "/" + path)
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    html = resp.text
    m = re.search(r"<table[^>]*marketcap-table.*?<tbody>(.*?)</tbody>", html, re.S | re.I)
    if not m:
        return {"error": "No marketcap-table found on " + url}
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", m.group(1), re.S | re.I)
    records = []
    for block in blocks:
        tds = re.findall(r"<td\b([^>]*)>(.*?)</td>", block, re.S | re.I)
        if len(tds) < 5:
            continue
        attrs0, body0 = tds[0]
        rk = re.search(r'data-sort="(\d+)"', attrs0)
        name = re.search(r'class="company-name"[^>]*>(.*?)</div>', tds[1][1], re.S)
        code = re.search(r'class="company-code"[^>]*>.*?<span class="rank">\d+</span>(.*?)</div>',
                         tds[1][1], re.S)
        mc = re.search(r'data-sort="([\d.eE+-]+)"', tds[2][0])
        pr = re.search(r'data-sort="([\d.eE+-]+)"', tds[3][0])
        ch = re.search(r'percentage-(green|red)"[^>]*>\s*([-+]?[\d.]+)%', tds[3][1], re.S)
        country = re.sub(r"<[^>]+>", "", tds[6][1]).strip() if len(tds) > 6 else ""
        if not (rk and name and mc):
            continue
        records.append({
            "Rank": int(rk.group(1)),
            "Name": re.sub(r"<[^>]+>", "", name.group(1)).strip(),
            "Code": re.sub(r"<[^>]+>", "", code.group(1)).strip() if code else "",
            "Market_Cap_USD_B": round(float(mc.group(1)) / 1e9, 3),
            "Price_USD": round(float(pr.group(1)) / 100.0, 2) if pr else None,
            "Change_1d_Pct": abs(float(ch.group(2))) * (1 if ch.group(1) == "green" else -1) if ch else 0.0,
            "Country": country,
        })
        if limit and len(records) >= int(limit):
            break
    if not records:
        return {"error": "Parsed zero rows from " + url}
    df = pd.DataFrame(records)
    return {
        "source": f"CompaniesMarketCap (LIVE real data): {url}",
        "page": path,
        "count": len(df),
        "columns": list(df.columns),
        "preview": df.head(5).to_dict(orient="records"),
        "_df": df,
    }


class _HTMLTableParser(HTMLParser):
    """Tiny stdlib HTML table parser - no lxml/bs4 needed."""

    def __init__(self):
        super().__init__()
        self.tables = []
        self.cur_table = None
        self.cur_row = None
        self.cur_cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.cur_table = []
        elif tag == "tr" and self.cur_table is not None:
            self.cur_row = []
        elif tag in ("td", "th") and self.cur_row is not None:
            self.cur_cell = {"th": tag == "th", "text": []}

    def handle_data(self, data):
        if self.cur_cell is not None:
            self.cur_cell["text"].append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cur_cell is not None:
            self.cur_row.append(self.cur_cell)
            self.cur_cell = None
        elif tag == "tr" and self.cur_row is not None:
            if self.cur_row:
                self.cur_table.append(self.cur_row)
            self.cur_row = None
        elif tag == "table" and self.cur_table is not None:
            if self.cur_table:
                self.tables.append(self.cur_table)
            self.cur_table = None


def _clean_html_cell(cell: Dict[str, Any]) -> str:
    return re.sub(r"\s+", " ", html.unescape("".join(cell["text"]))).strip()


def _coerce_numeric_series(series: pd.Series) -> pd.Series:
    """Convert '$1,234.56', '3.5%', '$25.3 T' etc. into floats when mostly numeric."""
    def conv(v):
        s = str(v).strip()
        if not s or s.lower() in ("nan", "none", "-", "—"):
            return np.nan
        # Remove Wikipedia citation/footnote markers BEFORE digit stripping,
        # otherwise "21,546,403[1]" becomes 215464031 and "[n 11]" becomes 111.
        s = re.sub(r"\[[^\]]*\]", "", s).strip()
        if not s or s.lower() in ("nan", "none", "-", "—"):
            return np.nan
        mult = 1.0
        m = re.search(r"([TBKM])\b", s, re.I)
        if m:
            mult = {"T": 1e12, "B": 1e9, "M": 1e6, "K": 1e3}[m.group(1).upper()]
        s = re.sub(r"[^0-9.\-+]", "", s)
        try:
            return float(s) * mult
        except ValueError:
            return np.nan

    converted = series.map(conv)
    non_null = series.astype(str).str.strip()
    valid = non_null[~non_null.isin(["", "nan", "None", "-", "—"])]
    if len(valid) >= 2 and converted.notna().sum() / len(valid) >= 0.7:
        return converted
    return series


def fetch_url_table(url: str) -> Dict[str, Any]:
    """Fetch any URL (HTML table, CSV, or JSON) and return a clean DataFrame."""
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    ctype = resp.headers.get("Content-Type", "").lower()

    if "csv" in ctype or url.lower().endswith(".csv"):
        df = pd.read_csv(io.StringIO(resp.text))
    elif "json" in ctype or url.lower().endswith(".json"):
        data = resp.json()
        if isinstance(data, dict):
            for key in ("data", "items", "results", "rows"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        df = pd.DataFrame(data)
    else:
        parser = _HTMLTableParser()
        parser.feed(resp.text)
        if not parser.tables:
            return {"error": f"No HTML table found at {url}"}
        # Pick the richest table (most rows x columns)
        best = max(parser.tables, key=lambda t: len(t) * max((len(r) for r in t), default=0))
        has_header = best and all(c["th"] for c in best[0])
        rows = [[_clean_html_cell(c) for c in r] for r in (best[1:] if has_header else best)]
        ncols = max(len(r) for r in rows)
        cols = ([_clean_html_cell(c) for c in best[0]] if has_header else []) or []
        if len(cols) != ncols:
            cols = [f"Column_{i + 1}" for i in range(ncols)]
        # Deduplicate column names
        seen = {}
        cols = [c or f"Column_{i + 1}" for i, c in enumerate(cols)]
        for i, c in enumerate(cols):
            if c in seen:
                seen[c] += 1
                cols[i] = f"{c}_{seen[c]}"
            else:
                seen[c] = 0
        df = pd.DataFrame([r + [""] * (ncols - len(r)) for r in rows], columns=cols)
        df = df[~df.apply(lambda row: all(str(v).strip() in ("", "nan", "None") for v in row), axis=1)]
        for col in df.columns:
            df[col] = _coerce_numeric_series(df[col])

    if df.empty:
        return {"error": f"Parsed an empty table from {url}"}
    return {
        "source": f"URL (LIVE): {url}",
        "url": url,
        "count": len(df),
        "columns": list(df.columns),
        "preview": df.head(5).to_dict(orient="records"),
        "_df": df,
    }


def fetch_data_from_api(params: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch to a real live data source; falls back to sample only on network failure."""
    url_param = params.get("url")
    if url_param and str(url_param).startswith("http"):
        from urllib.parse import urlparse
        host = urlparse(str(url_param)).netloc.lower()
        try:
            if "companiesmarketcap.com" in host:
                return fetch_companiesmarketcap(urlparse(str(url_param)).path or "/assets-by-market-cap/")
            return fetch_url_table(str(url_param))
        except Exception as e:
            return {"error": f"URL fetch failed for {url_param}: {e}"}
    source = str(params.get("source", "yahoo")).lower()
    if source in ("companiesmarketcap", "marketcap", "cmc", "assets"):
        try:
            return fetch_companiesmarketcap(
                params.get("path", "/assets-by-market-cap/"),
                params.get("limit", 100),
            )
        except Exception as e:
            return {"error": f"CompaniesMarketCap fetch failed: {e}"}
    try:
        if source in ("yahoo", "stock", "stocks", "alphavantage") and ALPHA_VANTAGE_KEY == "YOUR_ALPHA_VANTAGE_KEY_HERE":
            return fetch_yahoo_chart(
                params.get("symbol", "AAPL"),
                params.get("period", params.get("range", "3mo")),
                params.get("interval", "1d"),
            )
        if source in ("coingecko", "crypto", "btc", "bitcoin"):
            return fetch_coingecko(params.get("coin", "bitcoin"), int(params.get("days", 30)))
        if source in ("frankfurter", "fx", "forex", "currency"):
            return fetch_frankfurter(
                params.get("base", "USD"), params.get("symbols", "EUR,GBP,JPY"),
                params.get("start", "2025-01-01"), params.get("end", "2025-12-31"),
            )
        if source == "alphavantage":
            query = {
                "apikey": ALPHA_VANTAGE_KEY,
                "function": params.get("function", "GLOBAL_QUOTE"),
                "symbol": params.get("symbol", "AAPL"),
            }
            resp = requests.get("https://www.alphavantage.co/query", params=query, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if "Error Message" in data or "Note" in data:
                return {"error": data.get("Error Message") or data.get("Note")}
            return data
    except Exception as e:
        # Graceful fallback keeps the agent usable offline
        sample = load_dataset(sample="stocks")
        return {
            "source": f"SAMPLE FALLBACK (live {source} failed: {e})",
            "columns": sample["columns"],
            "rows": sample["_df"].to_dict(orient="records"),
            "count": len(sample["_df"]),
        }


# --- Tool 2: Safe Code Execution ---
def validate_code_code(code: str) -> bool:
    """Validate code only uses whitelisted imports and safe operations."""
    dangerous_patterns = [
        "import os", "import subprocess", "import sys", "import shutil",
        "import socket", "import pathlib", "import builtins", "import importlib",
        "__import__", "eval(", "exec(", "compile(", "open(", "os.system",
        "os.environ", "getattr(", "setattr(", "globals(", "locals(",
    ]
    code_lower = code.lower()
    for pattern in dangerous_patterns:
        if pattern in code_lower:
            return False
    return True


def execute_code_safely(code: str, df: Optional[pd.DataFrame] = None) -> str:
    """Execute Python analysis code with df/pd/np/plt pre-loaded."""
    import numpy as np
    if not validate_code_code(code):
        return "CODE BLOCKED: Dangerous patterns detected"

    local_vars = {"pd": pd, "np": np, "plt": plt, "df": df}
    output_buffer = io.StringIO()

    try:
        with contextlib.redirect_stdout(output_buffer):
            # Capture the last expression value too (e.g. "df.describe()")
            lines = code.strip().splitlines()
            exec_body = "\n".join(lines[:-1]) if lines else ""
            last_line = lines[-1].strip() if lines else ""
            is_expression = bool(last_line) and not last_line.startswith(
                ("#", "import ", "from ", "def ", "class ", "for ", "while ",
                 "if ", "else:", "elif ", "try:", "except", "with ", "return ")
            )
            try:
                compiled_last = compile(last_line, "<last>", "eval") if is_expression else None
            except SyntaxError:
                compiled_last = None

            if compiled_last is not None:
                exec(exec_body, local_vars)
                value = eval(compiled_last, local_vars)
                if value is not None:
                    print(value)
            else:
                exec(code, local_vars)
        result = output_buffer.getvalue().strip()
        return result[:3000] if result else "Code executed successfully (no output)"
    except Exception as e:
        return f"Runtime error: {type(e).__name__}: {str(e)}"


# --- Tool 3: Pandas Operations ---
def perform_pandas_operation(df: pd.DataFrame, operation: str) -> Any:
    operations = {
        "shape": lambda: df.shape,
        "columns": lambda: list(df.columns),
        "describe": lambda: df.describe().to_string(),
        "head": lambda: df.head().to_string(),
        "tail": lambda: df.tail().to_string(),
        "correlation": lambda: df.corr(numeric_only=True).to_string(),
        "missing": lambda: df.isnull().sum().to_dict(),
    }
    return operations.get(operation, lambda: "Unknown operation")()


# --- Tool 4: Chart Generation ---
def generate_chart(chart_type: str, data: Any, labels: Any,
                   title: str = "Analysis Chart", filename: str = "chart.png",
                   df: Optional[pd.DataFrame] = None,
                   column: Optional[str] = None,
                   labels_column: Optional[str] = None) -> str:
    try:
        if column is not None and df is not None and not isinstance(data, (list, dict)):
            data = {"column": column, "labels_column": labels_column}
        # Allow plotting directly from the active DataFrame
        if isinstance(data, dict) and "column" in data and df is not None:
            col = data["column"]
            lcol = data.get("labels_column") or labels_column or df.columns[0]
            labels = df[lcol].tolist()
            data = df[col].tolist()
            # Aggregate repeated categories (e.g. revenue by Region / Category)
            if len(labels) != len(set(labels)):
                grouped = pd.DataFrame({"_label": labels, "_value": data}).groupby("_label")["_value"].sum()
                labels, data = grouped.index.tolist(), grouped.values.tolist()
        elif isinstance(data, str) and df is not None:
            col = data.replace("df['", "").replace('df["', "").replace("']", "").replace('"]', "")
            labels = df[labels].tolist() if isinstance(labels, str) and labels in df.columns else list(range(len(df)))
            data = df[col].tolist()

        plt.figure(figsize=(10, 6))
        ctype = chart_type.lower()
        if ctype == "bar":
            plt.bar(labels[:len(data)], data[:len(data)], color='skyblue')
            plt.xlabel("Categories")
            plt.ylabel("Values")
            plt.xticks(rotation=45)
        elif ctype == "line":
            plt.plot(labels[:len(data)], data[:len(data)], marker='o', color='green')
            plt.xlabel("Categories")
            plt.ylabel("Values")
            plt.xticks(rotation=45)
        elif ctype == "pie":
            plt.pie(data[:6], labels=labels[:6], autopct='%1.1f%%', startangle=90)
        elif ctype in ("hist", "histogram"):
            plt.hist(data, bins=min(20, max(5, len(data) // 5)), color='steelblue', edgecolor='black')
            plt.xlabel("Value")
            plt.ylabel("Frequency")
        elif ctype == "scatter":
            plt.scatter(range(len(data)), data, color='coral')
            plt.xlabel("Index")
            plt.ylabel("Value")
        else:
            return f"Unsupported chart type '{chart_type}' (use bar/line/pie/histogram/scatter)"
        plt.title(title)
        plt.tight_layout()

        safe_name = os.path.basename(str(filename))
        if not safe_name.endswith(".png"):
            safe_name += ".png"
        path = os.path.join(OUTPUT_DIR, safe_name)
        plt.savefig(path, dpi=100, bbox_inches='tight')
        plt.close()
        return f"Chart saved to {path}"
    except Exception as e:
        return f"Chart error: {str(e)}"


# --- Tool 5: Report Generation ---
def generate_report(title: str, findings, conclusions,
                    filename: str = "report.md") -> str:
    # Accept either a list of strings or a single string
    if isinstance(findings, str):
        findings = [findings] if findings.strip() else []
    if isinstance(conclusions, str):
        conclusions = [conclusions] if conclusions.strip() else []

    report = f"# {title}\n\n"
    report += "## Findings\n"
    if findings:
        for i, finding in enumerate(findings, 1):
            report += f"{i}. {finding}\n"
    else:
        report += "*No specific findings recorded.*\n"

    report += "\n## Conclusions\n"
    if conclusions:
        for i, conclusion in enumerate(conclusions, 1):
            report += f"{i}. {conclusion}\n"
    else:
        report += "*No conclusions recorded.*\n"

    report += "\n---\n*Generated by From-Scratch AI Agent*"

    safe_name = os.path.basename(str(filename))
    if not safe_name.endswith(".md"):
        safe_name += ".md"
    path = os.path.join(OUTPUT_DIR, safe_name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(report)
        return f"Report saved to {path}\n\n{report}"
    except Exception as e:
        return f"Report error: {e}\n\n{report}"


# --- Tool 6: Downloadable PDF / Document Export ---
def save_session(state: Dict[str, Any]) -> None:
    """Persist the last completed analysis so a PDF can be requested afterwards."""
    serializable = {k: v for k, v in state.items() if not isinstance(v, pd.DataFrame)}
    with open(session_file(), "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, default=str)


def load_session() -> Dict[str, Any]:
    path = session_file()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


# --- Persistent Conversation Memory ---
MAX_MEMORY_TURNS = 10


def load_memory() -> Dict[str, Any]:
    """Load long-term conversation facts across runs and sessions."""
    path = memory_file()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"turns": [], "last_dataset": {}, "recent_results": []}


def save_memory(mem: Dict[str, Any]) -> None:
    mem["turns"] = mem.get("turns", [])[-MAX_MEMORY_TURNS:]
    mem["recent_results"] = mem.get("recent_results", [])[-30:]
    with open(memory_file(), "w", encoding="utf-8") as f:
        json.dump(mem, f, indent=2, default=str)


def reset_memory() -> None:
    save_memory({"turns": [], "last_dataset": {}, "recent_results": []})


def memory_context(mem: Dict[str, Any]) -> str:
    """Compact memory block injected into every prompt for follow-up questions."""
    turns = mem.get("turns", [])
    if not turns and not mem.get("last_dataset"):
        return "(no prior conversation memory)"

    lines = []
    if turns:
        lines.append("PREVIOUS TURNS (use these for follow-up questions):")
        for t in turns[-6:]:
            lines.append(f"  User: {str(t.get('user', ''))[:220]}")
            lines.append(f"  Assistant: {str(t.get('assistant', ''))[:400]}")

    ds = mem.get("last_dataset") or {}
    if ds:
        lines.append("LAST DATASET: " + json.dumps(ds, default=str)[:350])

    results = mem.get("recent_results", [])
    if results:
        lines.append("REMEMBERED FIGURES (exact values from prior tool runs):")
        for r in results[-14:]:
            lines.append(f"  - {r}")

    lines.append("If the follow-up only asks about prior findings, answer directly with FINAL_ANSWER "
                 "using these remembered figures. If it asks for a new dataset/symbol/period, fetch fresh data.")
    return "\n".join(lines)


def update_memory(mem: Dict[str, Any], query: str, answer: str,
                  dataset_info: Optional[Dict[str, Any]] = None,
                  observations: Optional[List[str]] = None) -> None:
    """Store the turn, latest dataset metadata, and exact numeric results."""
    mem.setdefault("turns", []).append({
        "user": query, "assistant": answer, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    })
    if dataset_info:
        mem["last_dataset"] = dataset_info
    tag = ""
    if dataset_info:
        tag = str(dataset_info.get("symbol") or dataset_info.get("coin") or dataset_info.get("base") or "")
    for obs in (observations or []):
        for line in str(obs).splitlines():
            clean = line.strip()
            if not clean or len(clean) > 140:
                continue
            # Keep lines containing an explicit numeric result (e.g. "Highest Close: 358.54")
            if re.search(r"[A-Za-z_].{0,40}:.{0,10}-?\d[\d,]*\.?\d*", clean):
                stored = f"[{tag}] {clean}" if tag else clean
                if stored not in mem.get("recent_results", []):
                    mem.setdefault("recent_results", []).append(stored)
    save_memory(mem)


def _wrap_lines(text: str, width: int = 96) -> List[str]:
    out = []
    for para in text.splitlines():
        clean = para.strip()
        if not clean:
            out.append("")
            continue
        out.extend(textwrap.wrap(clean, width=width) or [""])
    return out


def _draw_arc_text(img, text, cx, cy, radius, start_deg, end_deg, font, fill):
    """Place rotated glyphs along a circular arc for a genuine rubber-stamp look."""
    n = len(text)
    if n == 0:
        return
    step = (end_deg - start_deg) / max(n - 1, 1)
    for i, ch in enumerate(text):
        angle = start_deg + i * step
        rad = math.radians(angle)
        bbox = font.getbbox(ch)
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        glyph = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
        ImageDraw.Draw(glyph).text((12 - bbox[0], 12 - bbox[1]), ch, font=font, fill=fill)
        rot = angle - 90 if start_deg > end_deg else angle + 90
        glyph = glyph.rotate(rot, resample=Image.BICUBIC, expand=True)
        x = cx + radius * math.cos(rad) - glyph.width / 2
        y = cy - radius * math.sin(rad) - glyph.height / 2
        img.alpha_composite(glyph, (int(x), int(y)))


def _wobbly_circle(draw, cx, cy, r, width, fill, wobble=2.2, phase=0.0):
    """Slightly imperfect hand-stamped ring."""
    pts = []
    for deg in range(0, 361, 2):
        a = math.radians(deg)
        rr = r + wobble * math.sin(7 * a + phase) + 1.2 * math.cos(13 * a - phase)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    draw.line(pts, fill=fill, width=width, joint="curve")


def make_ay_tech_stamp_image(size: int = 900, brand: Optional[str] = None) -> "Image.Image":
    """Render a realistic, distressed ink rubber stamp as an RGBA image."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    brand = (brand or BRAND_NAME).strip().upper()

    font_bold = r"C:\Windows\Fonts\arialbd.ttf"
    font_serif = r"C:\Windows\Fonts\georgiab.ttf"
    if not os.path.exists(font_bold):
        font_bold = None
    if not os.path.exists(font_serif):
        font_serif = font_bold

    rng = np.random.default_rng(2026)
    S = size
    cx = cy = S // 2
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    col = (150, 26, 26, 215)  # faded crimson ink

    _wobbly_circle(d, cx, cy, 387, 12, col, wobble=2.5, phase=0.4)
    _wobbly_circle(d, cx, cy, 360, 4, col, wobble=1.5, phase=1.7)
    _wobbly_circle(d, cx, cy, 275, 7, col, wobble=1.8, phase=2.2)
    _wobbly_circle(d, cx, cy, 265, 2, col, wobble=1.0, phase=0.9)

    scale = S / 1000.0
    arc_font = ImageFont.truetype(font_bold, max(10, int(46 * scale))) if font_bold else ImageFont.load_default()
    title_size = int(124 * scale) if len(brand) <= 8 else int(100 * scale / max(1, len(brand) / 8))
    title_font = ImageFont.truetype(font_bold, max(16, title_size)) if font_bold else ImageFont.load_default()
    sub_font = ImageFont.truetype(font_serif, max(10, int(42 * scale))) if font_serif else ImageFont.load_default()
    date_font = ImageFont.truetype(font_bold, max(10, int(34 * scale))) if font_bold else ImageFont.load_default()

    _draw_arc_text(base, "CERTIFIED  •  DATA ANALYSIS", cx, cy, 317 * scale,
                   155, 25, arc_font, col)
    _draw_arc_text(base, f"OFFICIAL SEAL  •  {brand}", cx, cy, 317 * scale,
                   205, 335, arc_font, col)

    tb = d.textbbox((0, 0), brand, font=title_font)
    d.text((cx - (tb[2] - tb[0]) / 2 - tb[0], cy - (tb[3] - tb[1]) / 2 - 88 * scale - tb[1]),
           brand, font=title_font, fill=col)
    d.line([(cx - 158 * scale, cy + 18 * scale), (cx + 158 * scale, cy + 18 * scale)],
           fill=col, width=5)
    d.line([(cx - 135 * scale, cy + 27 * scale), (cx + 135 * scale, cy + 27 * scale)],
           fill=col, width=2)
    sb = d.textbbox((0, 0), "VERIFIED", font=sub_font)
    d.text((cx - (sb[2] - sb[0]) / 2 - sb[0], cy + 48 * scale - sb[1]),
           "VERIFIED", font=sub_font, fill=col)
    date_str = time.strftime("%d %b %Y")
    db = d.textbbox((0, 0), date_str, font=date_font)
    d.text((cx - (db[2] - db[0]) / 2 - db[0], cy + 112 * scale - db[1]),
           date_str, font=date_font, fill=col)

    for sx in (cx - 317 * scale, cx + 317 * scale):
        pts = []
        for k in range(10):
            a = math.radians(-90 + k * 36)
            rr = (16 if k % 2 == 0 else 7) * scale
            pts.append((sx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=col)

    # Distress: organic ink dropout + uneven pressure + slight smudge
    arr = np.array(base).astype(np.float32)
    alpha = arr[:, :, 3]
    h, w = alpha.shape
    coarse = rng.random((h // 14 + 1, w // 14 + 1))
    coarse_img = Image.fromarray((coarse * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
    coarse = np.array(coarse_img).astype(np.float32) / 255.0
    speckles = (rng.random((h, w)) < 0.14).astype(np.float32)
    grad = np.linspace(0.78, 1.0, w)[None, :]
    arr[:, :, 3] = alpha * np.clip((0.45 + 0.75 * coarse) * grad - speckles * 0.85, 0.0, 1.0)
    arr[:, :, :3] += rng.normal(0, 5, (h, w, 3))
    arr[:, :, :3] = np.clip(arr[:, :, :3], 0, 255)

    img = Image.fromarray(arr.astype(np.uint8), "RGBA")
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    img = img.rotate(-11, resample=Image.BICUBIC, expand=True)
    bbox = img.getbbox()
    if bbox:
        pad = 18
        img = img.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                        bbox[2] + pad, bbox[3] + pad))
    return img


def _add_fillable_stamp_field(pdf_path: str) -> None:
    """Inject an interactive AcroForm text field ('Stamp / Sign Here') via incremental PDF update."""
    with open(pdf_path, "rb") as f:
        data = f.read()
    text = data.decode("latin-1")

    sx = re.search(r"startxref\s+(\d+)\s+%%EOF", text)
    if not sx:
        return
    prev_xref = int(sx.group(1))

    page_matches = list(re.finditer(r"(\d+) 0 obj\s*<<\s*/Type /Page\b", text))
    cat_match = re.search(r"(\d+) 0 obj\s*<<\s*/Type /Catalog\b", text)
    if not page_matches or not cat_match:
        return

    page_num = int(page_matches[-1].group(1))
    cat_num = int(cat_match.group(1))
    max_obj = max(int(n) for n in re.findall(r"(\d+) 0 obj", text))
    widget_num, font_num = max_obj + 1, max_obj + 2

    def _insert_before_last_closure(obj_text: str, addition: str) -> str:
        idx = obj_text.rfind(">>")
        return obj_text[:idx] + addition + obj_text[idx:]

    # Updated last page with widget annotation
    p_start = page_matches[-1].start()
    p_end = text.find("endobj", p_start)
    new_page = _insert_before_last_closure(
        text[p_start:p_end], f" /Annots [ {widget_num} 0 R ] "
    )

    # Updated catalog with AcroForm
    c_start = cat_match.start()
    c_end = text.find("endobj", c_start)
    acroform = (f" /AcroForm << /Fields [ {widget_num} 0 R ] "
                f"/DA (/Helv 12 Tf 0 g) /DR << /Font << /Helv {font_num} 0 R >> >> >> ")
    new_cat = _insert_before_last_closure(text[c_start:c_end], acroform)

    widget = (
        f"{widget_num} 0 obj\n"
        f"<< /Type /Annot /Subtype /Widget /FT /Tx "
        f"/T (Reviewer Stamp / Signature) "
        f"/TU (Click here to type your name or stamp text) "
        f"/Rect [ 60 255 318 396 ] /P {page_num} 0 R /F 4 "
        f"/DA (/Helv 12 Tf 0.2 0.1 0.1 rg) "
        f"/MK << /BC [ 0.545 0.118 0.118 ] /BG [ 1 1 1 ] >> >>\n"
        f"endobj\n"
    ).encode("latin-1")
    font = (
        f"{font_num} 0 obj\n"
        f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\n"
        f"endobj\n"
    ).encode("latin-1")

    out = bytearray(data)
    entries = []
    for obj_num, obj_bytes in [
        (widget_num, widget), (font_num, font),
        (page_num, new_page.encode("latin-1")),
        (cat_num, new_cat.encode("latin-1")),
    ]:
        entries.append((obj_num, len(out)))
        out.extend(obj_bytes)

    xref_offset = len(out)
    xref = bytearray(f"xref\n".encode("latin-1"))
    for obj_num, off in sorted(entries):
        xref.extend(f"{obj_num} 1\n{off:010d} 00000 n \n".encode("latin-1"))
    xref.extend(
        f"trailer\n<< /Size {max_obj + 3} /Root {cat_num} 0 R /Prev {prev_xref} >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("latin-1")
    )
    out.extend(xref)
    with open(pdf_path, "wb") as f:
        f.write(out)


def export_pdf(title: str = "Data Analysis Report",
               filename: str = "analysis_report.pdf",
               include_charts: bool = True,
               state: Optional[Dict[str, Any]] = None) -> str:
    """
    Build a real downloadable multi-page PDF from the last run's answer,
    report text, and saved charts - using matplotlib PdfPages (no extra packages).
    """
    state = state or load_session()
    safe_name = os.path.basename(str(filename))
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    path = os.path.join(OUTPUT_DIR, safe_name)

    query = state.get("query", "(no query recorded)")
    final_answer = state.get("final_answer", "(no final answer recorded)")
    report_path = state.get("report_path")
    report_text = state.get("report_text", "")
    if report_path and os.path.exists(report_path) and not report_text:
        with open(report_path, "r", encoding="utf-8") as f:
            report_text = f.read()
    chart_paths = [p for p in state.get("chart_paths", []) if os.path.exists(p)]

    # Combine readable content for the text pages
    body = []
    body.append(f"QUERY: {query}")
    body.append(f"GENERATED: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    body.append("")
    body.append("=" * 90)
    body.append("FINAL ANSWER")
    body.append("=" * 90)
    body.append(final_answer)
    if report_text:
        body.append("")
        body.append("=" * 90)
        body.append("SAVED REPORT")
        body.append("=" * 90)
        body.append(report_text.replace("# ", "").replace("*", ""))
    # Convert flag emoji (🇺🇸) to readable ISO codes (US) so matplotlib fonts render cleanly
    body = [re.sub(r"[\U0001F1E6-\U0001F1FF]{2}",
                   lambda m: "".join(chr(ord(c) - 0x1F1E6 + 65) for c in m.group(0)), line)
            for line in body]
    lines = _wrap_lines("\n".join(body))
    pages: List[List[str]] = [lines[i:i + 54] for i in range(0, len(lines), 54)] or [["(empty)"]]
    page_images: List[np.ndarray] = []  # exact rendered PDF pages, reused by export_video

    try:
        with PdfPages(path) as pdf:
            for page_num, page_lines in enumerate(pages, 1):
                fig = Figure(figsize=(8.27, 11.69))
                canvas = FigureCanvasAgg(fig)
                ax = fig.add_axes([0.07, 0.07, 0.86, 0.88])
                ax.axis('off')
                ax.text(0, 1.02, title, fontsize=16, fontweight='bold', va='top')
                ax.text(0, 0.99, f"Page {page_num} of {len(pages) + (len(chart_paths) if include_charts else 0)}",
                        fontsize=8, color='gray', va='top')
                ax.text(0, 0.95, "\n".join(page_lines), fontsize=8.5,
                        va='top', family='monospace', wrap=True)
                canvas.draw()
                page_images.append(np.asarray(canvas.buffer_rgba())[:, :, :3].copy())
                pdf.savefig(fig)
                plt.close(fig)

            if include_charts:
                for chart in chart_paths:
                    fig = Figure(figsize=(8.27, 11.69))
                    canvas = FigureCanvasAgg(fig)
                    ax = fig.add_axes([0.05, 0.08, 0.90, 0.85])
                    ax.imshow(plt.imread(chart))
                    ax.set_title(os.path.basename(chart), fontsize=11)
                    ax.axis('off')
                    canvas.draw()
                    page_images.append(np.asarray(canvas.buffer_rgba())[:, :, :3].copy())
                    pdf.savefig(fig)
                    plt.close(fig)

            # Final page: AY TECH official seal + stamp / sign-off area
            from matplotlib.patches import Rectangle
            fig = Figure(figsize=(8.27, 11.69))
            canvas = FigureCanvasAgg(fig)
            ax = fig.add_axes([0.06, 0.06, 0.88, 0.88])
            ax.axis('off')
            ax.text(0, 0.99, "CERTIFICATION & STAMP", fontsize=16,
                    fontweight='bold', va='top')
            ax.text(0, 0.94,
                    "Certified by AY TECH - From-Scratch Data Analysis Agent\n"
                    f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
                    fontsize=9, color='#444444', va='top')

            # Dashed box where the recipient can stamp / sign
            ax.add_patch(Rectangle((0.02, 0.26), 0.54, 0.22, fill=False,
                                   edgecolor='#8B1E1E', linewidth=1.4,
                                   linestyle='--', transform=ax.transAxes))
            ax.text(0.05, 0.455, "REVIEWER STAMP / SIGN HERE", fontsize=10,
                    fontweight='bold', color='#8B1E1E', transform=ax.transAxes)
            ax.text(0.05, 0.28, "Click inside this box to type your stamp or signature\n"
                               "(fillable PDF field), or print and stamp by hand.",
                    fontsize=8, color='#666666', va='bottom', transform=ax.transAxes)

            stamp_img = make_ay_tech_stamp_image(brand=BRAND_NAME)
            ax.imshow(stamp_img, transform=ax.transAxes,
                      extent=(0.57, 0.99, 0.52, 0.83), aspect='auto', zorder=3)
            ax.text(0.02, 0.12, f"{BRAND_NAME}  |  Verified analytical document",
                    fontsize=9, color='#8B1E1E', fontweight='bold')
            canvas.draw()
            page_images.append(np.asarray(canvas.buffer_rgba())[:, :, :3].copy())
            pdf.savefig(fig)
            plt.close(fig)

            info = pdf.infodict()
            info['Title'] = title
            info['Author'] = f"{BRAND_NAME} - Automated Data Analysis Agent"
            info['Subject'] = query[:180]

        # Make the reviewer stamp box an interactive fillable PDF field
        _add_fillable_stamp_field(path)
        state["pdf_path"] = path
        state["pdf_pages"] = page_images
        state["pdf_title"] = title

        size_kb = os.path.getsize(path) / 1024
        return (f"PDF READY: {path} ({size_kb:.1f} KB, "
                f"{len(pages)} text page(s), {len(chart_paths) if include_charts else 0} chart page(s), "
                f"1 {BRAND_NAME} certification/stamp page)\n"
                f"DOWNLOADABLE FILE: {path}")
    except Exception as e:
        return f"PDF export error: {type(e).__name__}: {e}"


def export_document(format: str = "pdf", title: str = "Data Analysis Report",
                    filename: str = "analysis_report.pdf", state: Optional[Dict[str, Any]] = None) -> str:
    """Tool entry point for exporting the completed analysis as a downloadable document."""
    if str(format).lower() in ("pdf", "downloadable pdf", "document"):
        return export_pdf(title=title, filename=filename, state=state)
    return f"Unsupported document format '{format}' (use 'pdf')"


def export_video(filename: str = "report_video.mp4",
                 seconds_per_page: float = 3.0,
                 state: Optional[Dict[str, Any]] = None) -> str:
    """
    Turn the EXACT rendered PDF pages into a universally playable MP4.
    Priority 1: Use imageio + ffmpeg (H.264 / libx264, plays in all browsers).
    Priority 2: Fall back to OpenCV mp4v (fastest on Windows, limited codec support).
    Always outputs: (1) an MP4 in OUTPUT_DIR, and (2) a Canva-ready kit folder
    with numbered slide PNGs, a timed voiceover script, and an import guide.
    """
    import os
    from pathlib import Path
    state = state or load_session()
    pages = state.get("pdf_pages")
    if not pages:
        stem = os.path.splitext(os.path.basename(str(filename)))[0] or "analysis"
        pdf_out = export_pdf(title=state.get("pdf_title", "Data Analysis Report"),
                             filename=stem + ".pdf", state=state)
        if "PDF READY" not in pdf_out:
            return f"Video export failed while building PDF: {pdf_out}"
        pages = state.get("pdf_pages") or []
    if not pages:
        return "Video export error: no PDF pages rendered"

    try:
        import cv2
    except Exception as e:
        return f"Video export error: OpenCV not available ({e})"

    safe = os.path.basename(str(filename))
    if not safe.lower().endswith(".mp4"):
        safe += ".mp4"
    video_path = os.path.join(OUTPUT_DIR, safe)

    # ── Priority 1 — imageio-ffmpeg (H.264 / libx264) ────────────────────────
    try:
        import imageio_ffmpeg, imageio
        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        fps = 24
        W, H = 720, 1018  # A4 aspect at 1080p-equivalent height
        with imageio.get_writer(video_path, fps=fps, codec="libx264",
                                ffmpeg_params=["-pix_fmt", "yuv420p"]) as writer:
            for i, page in enumerate(pages):
                pg = (page * 255).astype("uint8") if hasattr(page, "dtype") and page.dtype != "uint8" else page
                pg = pg[:, :, :3]  # drop alpha if present
                if pg.shape[1] != W or pg.shape[0] != H:
                    pg = cv2.resize(pg, (W, H), interpolation=cv2.INTER_LINEAR)
                # Gentle fade in across first 0.75 s, then hold
                fade_ns = int(0.75 * fps)
                for t in range(int(round(3.0 * fps))):  # 3s default display per page
                    alpha = min(1.0, t / max(1, fade_ns))
                    blended = (pg.astype("float32") * alpha +
                               255.0 * (1.0 - alpha)).astype("uint8")
                    writer.append_data(blended)
        used = "imageio-ffmpeg (libx264 H.264 MP4)"
    except Exception as e1:
        # ── Priority 2 — OpenCV mp4v fallback ─────────────────────────────────
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(video_path, fourcc, fps, (W, H))
        if not writer.isOpened():
            return ("Video export error: could not open MP4 writer (mp4v codec unavailable). "
                    "Install imageio-ffmpeg or ensure a ffmpeg build with libx264 is on PATH. "
                    "Falling back to OpenCV mp4v output only.")
        used = "OpenCV mp4v"

        for i, page in enumerate(pages):
            pg = cv2.cvtColor(page, cv2.COLOR_RGB2BGR)
            n = int(round(3.0 * fps))  # 3s per page
            fade_frames = min(int(0.35 * fps), n // 3)
            for f in range(n):
                t = f / max(1, n - 1)
                scale = 1.0 + 0.035 * t  # gentle Ken Burns push-in
                nw, nh = int(pg.shape[1] * scale), int(pg.shape[0] * scale)
                zoomed = cv2.resize(pg, (nw, nh), interpolation=cv2.INTER_LINEAR)
                y0, x0 = max(0, (nh - H) // 2), max(0, (nw - W) // 2)
                frame = zoomed[y0:y0 + H, x0:x0 + W]
                if frame.shape[0] < H or frame.shape[1] < W:
                    frame = cv2.copyMakeBorder(frame, 0, H - frame.shape[0],
                                               0, W - frame.shape[1],
                                               cv2.BORDER_CONSTANT, value=(255, 255, 255))
                if f < fade_frames:
                    alpha = f / max(1, fade_frames)
                    frame = cv2.addWeighted(np.full_like(frame, 255), 1 - alpha,
                                           frame, alpha, 0)
                progress = int(W * (i + t) / len(pages))
                cv2.rectangle(frame, (0, H - 6), (progress, H - 6), (30, 30, 139), -1)
                cv2.putText(frame, f"{BRAND_NAME}  |  Page {i + 1}/{len(pages)}",
                            (20, H - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                            (30, 30, 139), 1, cv2.LINE_AA)
                writer.write(frame)

    # ── Canva-ready kit (always runs regardless of codec used) ────────────────
    kit = os.path.join(OUTPUT_DIR, "canva_kit_" + os.path.splitext(safe)[0])
    os.makedirs(kit, exist_ok=True)
    for i, page in enumerate(pages, 1):
        cv2.imwrite(os.path.join(kit, f"slide_{i:02d}.png"),
                    cv2.cvtColor((page * 255).astype("uint8") if hasattr(page, "dtype") else page,
                                 cv2.COLOR_RGB2BGR))

    narration = re.sub(r"[#*`_]", "", str(state.get("final_answer", ""))).strip()
    if not narration:
        narration = re.sub(r"[#*`_]", "", str(state.get("report_text", ""))).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narration) if s.strip()]
    with open(os.path.join(kit, "canva_voiceover.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"{BRAND_NAME} — Automated Report Video Script\n")
        fh.write(f"Total slides: {len(pages)} | ~3.0s per slide | total ~{len(pages) * 3.0:.1f}s\n\n")
        for i in range(len(pages)):
            start = i * 3.0
            chunk = sentences[i::len(pages)] if len(pages) > 0 else []
            fh.write(f"[Slide {i + 1} | {start:.1f}s–{start + 3.0:.1f}s]\n")
            fh.write((" ".join(chunk) if chunk else f"See slide {i + 1} for the certified figures.") + "\n\n")
    with open(os.path.join(kit, "CANVA_IMPORT_GUIDE.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"CANVA WORKFLOW — {BRAND_NAME} Report Video\n")
        fh.write("=" * 60 + "\n\n")
        fh.write("OPTION A — Fastest (Canva Magic Studio):\n")
        fh.write(f"1. Open Canva → Create a design → upload {os.path.basename(video_path) or 'the MP4'}.\n")
        fh.write("2. Use Magic Studio / 'Convert MP4 to video' (or import slide_01.png... as pages).\n")
        fh.write("3. Paste canva_voiceover.txt into Magic Write / Voiceover (or record your own).\n")
        fh.write("4. Apply your AY TECH brand kit + stamp, then Share → Download → MP4.\n\n")
        fh.write("OPTION B — Bulk-create for clients (Canva Connect API):\n")
        fh.write("Upload slide PNGs + voiceover script as autofill CSV rows via Canva Connect\n")
        fh.write("autofill/export endpoints (requires Canva OAuth + Pro/Teams plan).\n\n")
        fh.write("OPTION C — Already done locally:\n")
        fh.write(f"The MP4 at {video_path} is ready to post with no Canva account needed.\n")

    size_kb = os.path.getsize(video_path) / 1024
    duration = len(pages) * 3.0
    return (f"VIDEO READY: {video_path} ({size_kb:.1f} KB, {duration:.1f}s, "
            f"{len(pages)} animated PDF pages, 720×1018, MP4 [{used}])\n"
            f"CANVA-READY KIT: {kit} (slide PNGs, canva_voiceover.txt, CANVA_IMPORT_GUIDE.txt)\n"
            f"DOWNLOADABLE VIDEO: {video_path}")
    if not narration:
        narration = re.sub(r"[#*`_]", "", str(state.get("report_text", ""))).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narration) if s.strip()]
    with open(os.path.join(kit, "canva_voiceover.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"{BRAND_NAME} — Automated Report Video Script\n")
        fh.write(f"Total slides: {len(pages)} | {hold:.1f}s per slide\n\n")
        for i in range(len(pages)):
            start = i * hold
            chunk = sentences[i::len(pages)]
            fh.write(f"[Slide {i + 1} | {start:.1f}s–{start + hold:.1f}s]\n")
            fh.write((" ".join(chunk) if chunk else f"See slide {i + 1} for the certified figures.") + "\n\n")
    pdf_path = state.get("pdf_path", "")
    with open(os.path.join(kit, "CANVA_IMPORT_GUIDE.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"CANVA WORKFLOW — {BRAND_NAME} Report Video\n")
        fh.write("=" * 60 + "\n\n")
        fh.write("OPTION A — Fastest (Canva Magic Studio):\n")
        fh.write(f"1. Open Canva -> Create a design -> upload {os.path.basename(pdf_path) or 'the PDF'}.\n")
        fh.write("2. Use Magic Studio / 'Convert PDF to video' (or import slide_01.png... as pages).\n")
        fh.write("3. Paste canva_voiceover.txt into Magic Write / Voiceover (or record your own).\n")
        fh.write("4. Apply your AY TECH brand kit + stamp, then Share -> Download -> MP4.\n\n")
        fh.write("OPTION B — Bulk-create for clients (Canva Connect API):\n")
        fh.write("Upload slide PNGs + voiceover script as autofill CSV rows via Canva Connect\n")
        fh.write("autofill/export endpoints (requires Canva OAuth + Pro/Teams plan).\n\n")
        fh.write("OPTION C — Already done locally:\n")
        fh.write(f"The MP4 at {video_path} is ready to post with no Canva account needed.\n")

    size_kb = os.path.getsize(video_path) / 1024
    duration = len(pages) * hold
    return (f"VIDEO READY: {video_path} ({size_kb:.1f} KB, {duration:.1f}s, "
            f"{len(pages)} animated PDF pages, {W}x{H}, MP4)\n"
            f"CANVA-READY KIT: {kit} (slide PNGs, canva_voiceover.txt, CANVA_IMPORT_GUIDE.txt)\n"
            f"DOWNLOADABLE VIDEO: {video_path}")


# ============================================================================
# 3. CORE: PROMPT & PARSING
# ============================================================================

SYSTEM_PROMPT = """You are a rigorous Data Analysis Agent with access to tools.

AVAILABLE TOOLS (choose ONE per turn):
1. load_data: Load a CSV file or built-in sample dataset.
   Params: {"path": "sales.csv"} OR {"sample": "sales"} OR {"sample": "stocks"}
2. fetch_data: Fetch REAL LIVE data (no API key needed).
   ANY URL works: {"url": "https://example.com/page-with-table"} -> auto-extracts the main HTML table/CSV/JSON into df.
   Or choose source:
   - "yahoo" (stocks): {"source":"yahoo","symbol":"AAPL","period":"3mo"}
   - "coingecko" (crypto): {"source":"coingecko","coin":"bitcoin","days":30}
   - "frankfurter" (ECB FX rates): {"source":"frankfurter","base":"USD","symbols":"EUR,GBP","start":"2025-01-01","end":"2025-12-31"}
   - "companiesmarketcap" (LIVE table of top assets: gold, BTC, ETFs, companies):
       {"source":"companiesmarketcap","path":"/assets-by-market-cap/","limit":100}
       df columns: Rank, Name, Code, Market_Cap_USD_B, Price_USD, Change_1d_Pct, Country
       Other pages work too: "path":"/artificial-intelligence/largest-ai-companies-by-marketcap/"
   The full dataset becomes `df` for run_code. Use run_code for exact aggregates.
3. run_code: Execute Python analysis code. Variables pd, np, plt, df are pre-loaded.
   Use print() or end with an expression to see output. No file/os imports allowed.
   Params: {"code": "print(df.groupby('month')['Revenue'].sum())"}
4. perform_op: Quick pandas op on df.
   operation: shape, columns, head, tail, describe, correlation, missing
   Params: {"operation": "describe"}
5. generate_chart: Save a PNG chart to disk.
   type: bar, line, pie, histogram, scatter; title, filename.
   BEST: plot full df column -> {"type":"line","data":{"column":"Close","labels_column":"Date"},"title":"AAPL Close","filename":"aapl_close.png"}
   Or explicit arrays -> {"type":"bar","data":[...],"labels":[...]}
6. write_report: Save a markdown report to disk.
   Params: {"title":"...","findings":["..."],"conclusions":["..."],"filename":"report.md"}
7. export_pdf: Build a DOWNLOADABLE multi-page PDF with the final answer, report, and all charts.
   Call this after analysis/report/charts are done, when the user asks for a PDF/document/download.
   Params: {"title":"...","filename":"analysis_report.pdf"}
8. export_video: Turn the EXACT generated PDF pages into a real MP4 video (animated slides +
   fade/Ken Burns) AND a Canva-ready kit (slide PNGs, voiceover script, Canva import guide).
   Call this LAST when the user asks for a video / MP4 / Canva / reel / animated PDF.
   Params: {"filename":"report_video.mp4","seconds_per_page":3.0}

STRICT RESPONSE FORMAT:
THOUGHT: [brief reasoning about the single next step]
ACTION: [one tool name from the list above]
ACTION_INPUT: [valid JSON object with parameters]

Then STOP and wait for OBSERVATION. Never invent an OBSERVATION.
When you have enough evidence, reply with ONLY:
THOUGHT: [summary of what the data showed]
FINAL_ANSWER: [grounded answer using EXACT numbers from observations]

CRITICAL RULES:
- NEVER put ACTION and FINAL_ANSWER in the same response.
- Use only numbers that actually appeared in OBSERVATIONs. Never guess or fabricate results.
- Use 2-5 tool calls, then finish with FINAL_ANSWER.
- ACTION_INPUT must be valid JSON with double quotes.
- Work autonomously; never ask the user questions.
- When a URL is provided, ALWAYS call fetch_data with {"url": "<that exact URL>"} FIRST.
- When the user asks for advice / recommendations / "best thing to do", end FINAL_ANSWER with
  3-5 concrete, actionable recommendations and one clear TOP ACTION, each justified with EXACT
  numbers from OBSERVATIONs. Also put those recommendations in write_report conclusions.
"""

def _extract_json_object(text: str, start: int) -> Optional[str]:
    """Extract a balanced {...} JSON object starting at index `start`."""
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == '\\':
                escaped = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
    return None


def parse_agent_response(text: str) -> Optional[Dict[str, Any]]:
    """Parse LLM output into thought / action / action_input / final_answer."""
    try:
        thought_match = re.search(r'(?m)^\s*THOUGHT:\s*(.+?)\n', text, re.DOTALL)
        thought = thought_match.group(1).strip() if thought_match else "No thought found"

        # Anchor to a line start so "TOP ACTION:" inside advice is NOT mistaken for a tool call
        action_match = re.search(r'(?m)^\s*ACTION:\s*(\w+)([^\n]*)', text)
        action = action_match.group(1) if action_match else None

        # ACTION_INPUT may be on its own line OR inline after ACTION:
        action_input = None
        raw_json = None
        inline_json = None
        if action_match:
            brace = action_match.group(2).find('{')
            if brace != -1:
                inline_json = _extract_json_object(text, action_match.start(2) + brace)
        input_start = re.search(r'ACTION_INPUT:\s*\{', text)
        if input_start:
            raw_json = _extract_json_object(text, input_start.end() - 1)
        if raw_json is None or (raw_json.strip() in ("{}", "{ }") and inline_json):
            raw_json = inline_json

        if raw_json is not None:
            try:
                action_input = json.loads(raw_json)  # <-- CRITICAL STEP
            except json.JSONDecodeError:
                action_input = {"raw": raw_json}

        final_match = re.search(r'FINAL_ANSWER:\s*(.+?)$', text, re.DOTALL)
        final_answer = final_match.group(1).strip() if final_match else None

        return {
            "thought": thought,
            "action": action,
            "action_input": action_input,
            "final_answer": final_answer,
            "raw_text": text
        }
    except Exception as e:
        return {
            "thought": f"Parse error: {str(e)}",
            "action": None,
            "action_input": None,
            "final_answer": None
        }


# ============================================================================
# 4. THE AGENT LOOP
# ============================================================================

def execute_tool(action: str, action_input: Optional[Dict],
                 df: Optional[pd.DataFrame], default_path: Optional[str] = None,
                 session_state: Optional[Dict[str, Any]] = None) -> Any:
    """Dispatch to the correct tool based on parsed action."""
    args = action_input or {}

    if action == "load_data":
        if args.get("url"):
            return fetch_data_from_api({"url": args["url"]})
        # A client file passed via --file / batch always wins over a generic sample request
        use_path = args.get("path") or default_path
        result = load_dataset(path=use_path,
                              sample=args.get("sample", "sales") if not use_path else "sales")
        return result

    elif action == "fetch_data":
        params = args.get("params", {})
        return fetch_data_from_api({**params, **{k: v for k, v in args.items() if k != "params"}})

    elif action == "run_code":
        return execute_code_safely(args.get("code", ""), df)

    elif action == "perform_op":
        operation = args.get("operation", "")
        if df is not None:
            return perform_pandas_operation(df, operation)
        return "Need dataframe first - use load_data or fetch_data"

    elif action == "generate_chart":
        return generate_chart(
            args.get("type", "bar"),
            args.get("data", [1, 2, 3, 4, 5]),
            args.get("labels", ["A", "B", "C", "D", "E"]),
            title=args.get("title", "Analysis Chart"),
            filename=args.get("filename", "chart.png"),
            df=df,
            column=args.get("column"),
            labels_column=args.get("labels_column"),
        )

    elif action == "write_report":
        return generate_report(
            args.get("title", "Analysis Report"),
            args.get("findings", []),
            args.get("conclusions", []),
            filename=args.get("filename", "report.md"),
        )

    elif action in ("export_pdf", "export_document", "download_pdf"):
        return export_document(
            format=args.get("format", "pdf"),
            title=args.get("title", "Data Analysis Report"),
            filename=args.get("filename", "analysis_report.pdf"),
            state=session_state,
        )

    elif action in ("export_video", "generate_video", "make_video", "pdf_to_video"):
        return export_video(
            filename=args.get("filename", "report_video.mp4"),
            seconds_per_page=args.get("seconds_per_page", 3.0),
            state=session_state,
        )

    else:
        return ("Unknown action: " + action + ". Valid: load_data, fetch_data, run_code, "
                "perform_op, generate_chart, write_report, export_pdf, export_video")


def try_create_dataframe(api_result: Any) -> Optional[pd.DataFrame]:
    """Try to create DataFrame from various tool response formats."""
    try:
        if isinstance(api_result, pd.DataFrame):
            return api_result
        if not isinstance(api_result, dict):
            return None
        if "_df" in api_result and isinstance(api_result["_df"], pd.DataFrame):
            return api_result["_df"]
        if "rows" in api_result and isinstance(api_result["rows"], list):
            return pd.DataFrame(api_result["rows"])
        if "Time Series (Daily)" in api_result:
            ts = api_result["Time Series (Daily)"]
            rows = [{"Date": date, **{k.split(". ")[-1]: float(v) for k, v in vals.items()}}
                    for date, vals in ts.items()]
            return pd.DataFrame(rows)
        if "Global Quote" in api_result:
            quote = api_result["Global Quote"]
            if isinstance(quote, dict):
                return pd.DataFrame([{k.split(". ")[-1]: v for k, v in quote.items()}])
        if "data" in api_result:
            return pd.DataFrame(api_result["data"])
        return None
    except Exception:
        return None


def _clean_answer(text: str) -> str:
    return re.sub(r'^[\"\'\s]+|[\"\'\s]+$', '', text.strip())


def _is_memory_recall(query: str) -> bool:
    """True for follow-up questions asking only about prior findings."""
    q = query.lower().strip()
    return bool(re.match(
        r"^(what (was|were|did)|which (was|were)|remind me|recall|from (before|memory|last)|"
        r"in (our|the) (last|previous)|tell me again|repeat|summarize (that|the last|our)|"
        r"how much was|how many were)\b", q
    ))


def _required_tools(query: str) -> Dict[str, str]:
    """Map keywords in the user query to tools that must actually run."""
    if _is_memory_recall(query):
        return {}  # Answer directly from conversation memory, no tools required
    q = query.lower()
    required = {}
    if any(w in q for w in ("report", "markdown", ".md", "write up")):
        required["write_report"] = "You must call write_report to actually save the report file."
    if any(w in q for w in ("chart", "plot", "graph", "visualiz", "png")):
        required["generate_chart"] = "You must call generate_chart to actually save the chart file."
    if any(w in q for w in ("csv", "dataset", "excel", "load ")) and not any(
        w in q for w in ("stock", "aapl", "msft", "tsla", "nvda", "bitcoin", "btc", "crypto", "exchange rate", "forex", "fx ")
    ):
        required["load_data"] = "You must call load_data to load the dataset."
    if any(w in q for w in ("trend", "monthly", "group", "average", "correlat", "top ", "statistics", "analyze", "analysis")):
        required["analysis"] = "You must call run_code or perform_op to compute real numbers."
    video_requested = any(w in q for w in ("video", "mp4", "canva", "reel", "animated pdf", "movie"))
    if video_requested or any(w in q for w in ("pdf", "downloadable", "download ", "export document", "save as a document")):
        required["export_pdf"] = "You must call export_pdf to create the downloadable PDF (required before any video)."
    if video_requested:
        required["export_video"] = "You must call export_video LAST to create the MP4 and Canva-ready kit."
    if re.search(r"https?://", q):
        required["url_data"] = "You must call fetch_data with the exact URL from the query first."
    return required


def run_agent_loop(user_query: str, max_iterations: int = 8,
                   default_path: Optional[str] = None) -> str:
    """Main agent loop - Thought / Action / Observation with grounded history."""

    history: List[str] = []
    df: Optional[pd.DataFrame] = None
    force_final = False  # After an action, require a grounded FINAL_ANSWER or next action
    tools_used: set = set()
    required = _required_tools(user_query)
    chart_paths: List[str] = []
    report_path: Optional[str] = None
    report_text: str = ""
    pdf_filename: str = "analysis_report.pdf"
    video_filename: str = "report_video.mp4"
    pdf_title: str = "Data Analysis Report"
    memory = load_memory()
    dataset_info: Optional[Dict[str, Any]] = None
    numeric_observations: List[str] = []

    for iteration in range(max_iterations):
        print(f"\n{'='*50}")
        print(f"ITERATION {iteration + 1}/{max_iterations}")
        print('='*50)

        history_block = "\n".join(history) if history else "(none yet)"
        ending = (
            "THOUGHT:"
            if not force_final
            else "THOUGHT: [reflect on the latest OBSERVATION, then either choose one more ACTION or give FINAL_ANSWER using exact observed numbers]\n"
        )

        file_hint = (
            f"\nDATA FILE ASSIGNED FOR THIS RUN: {default_path}\n"
            f"When you need data, call load_data with {{\"path\": \"{default_path}\"}} "
            f"(do not request a built-in sample dataset).\n"
            if default_path else ""
        )
        prompt = f"""{SYSTEM_PROMPT}
{file_hint}
CONVERSATION MEMORY:
{memory_context(memory)}

User Query: "{user_query}"

TOOL HISTORY (all observations so far):
{history_block}

{ending}"""

        try:
            response = MODEL.generate_content(prompt)
            response_text = response.text if hasattr(response, 'text') else str(response)
        except Exception as e:
            return f"LLM API error: {str(e)}"

        print(f"LLM Output:\n{response_text[:600]}...")

        parsed = parse_agent_response(response_text)
        has_action = bool(parsed["action"])
        has_final = bool(parsed["final_answer"])

        # Accept FINAL_ANSWER only when no ACTION was emitted in this same response
        # AND every requested deliverable was actually produced by a tool
        if has_final and not has_action:
            missing = []
            for tool_name, reminder in required.items():
                if tool_name == "analysis":
                    if not ({"run_code", "perform_op"} & tools_used):
                        missing.append(reminder)
                elif tool_name == "url_data":
                    if not ({"fetch_data", "load_data"} & tools_used):
                        missing.append(reminder)
                elif tool_name not in tools_used:
                    missing.append(reminder)
            if missing:
                history.append("SYSTEM CHECK: Not finished yet - " + " ".join(missing))
                force_final = True
                continue
            answer = _clean_answer(parsed["final_answer"])
            state = {
                "query": user_query,
                "final_answer": answer,
                "report_path": report_path,
                "report_text": report_text,
                "chart_paths": chart_paths,
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_session(state)
            # Regenerate PDF once the final grounded answer is known, then the video from it
            pdf_note = ""
            if "export_pdf" in tools_used or "export_video" in tools_used:
                pdf_note = "\n\n" + export_pdf(title=pdf_title, filename=pdf_filename, state=state)
            if "export_video" in tools_used:
                pdf_note += "\n\n" + export_video(filename=video_filename, state=state)
            update_memory(memory, user_query, answer, dataset_info, numeric_observations)
            return f"{answer}\n\n(Generated by agent in {iteration + 1} iterations){pdf_note}"

        if not has_action:
            # Model forgot the format - nudge once by continuing loop
            history.append(f"ASSISTANT (format error, retry): {response_text[:400]}")
            force_final = True
            continue

        thought = parsed["thought"]
        action = parsed["action"]
        action_input = parsed["action_input"] or {}

        print(f"THOUGHT: {thought}")
        print(f"ACTION: {action}")
        print(f"INPUT: {action_input}")

        tools_used.add(action)
        current_state = {
            "query": user_query,
            "final_answer": "(in progress)",
            "report_path": report_path,
            "report_text": report_text,
            "chart_paths": chart_paths,
        }
        result = execute_tool(action, action_input, df,
                              default_path=default_path, session_state=current_state)

        # Track produced artifacts for the downloadable PDF
        if action == "generate_chart":
            m = re.search(r"Chart saved to (.+\.png)", str(result))
            if m and m.group(1) not in chart_paths:
                chart_paths.append(m.group(1))
        elif action == "write_report":
            m = re.search(r"Report saved to (.+\.md)", str(result))
            if m:
                report_path = m.group(1)
                report_text = str(result).split("\n\n", 1)[-1] if "\n\n" in str(result) else ""
        elif action in ("export_pdf", "export_document", "download_pdf"):
            pdf_filename = str(action_input.get("filename", pdf_filename))
            pdf_title = str(action_input.get("title", pdf_title))
        elif action in ("export_video", "generate_video", "make_video", "pdf_to_video"):
            video_filename = str(action_input.get("filename", video_filename))

        # Remember dataset identity and exact numeric outputs for follow-ups
        if action in ("fetch_data", "load_data") and isinstance(result, dict):
            dataset_info = {
                k: result.get(k) for k in
                ("source", "symbol", "coin", "base", "currency", "period", "count", "shape", "columns")
                if result.get(k) is not None
            }
        if action in ("run_code", "perform_op"):
            numeric_observations.append(str(result)[:1500])

        # Never send internal DataFrame to the LLM
        observation = result
        if isinstance(result, dict) and "_df" in result:
            observation = {k: v for k, v in result.items() if k != "_df"}
        if isinstance(result, dict) and action == "fetch_data" and "rows" in result:
            rows = result["rows"]
            numeric_summary = {}
            if rows and isinstance(rows[0], dict):
                sample_df = pd.DataFrame(rows)
                for col in sample_df.select_dtypes(include="number").columns:
                    numeric_summary[col] = {
                        "min": round(float(sample_df[col].min()), 4),
                        "max": round(float(sample_df[col].max()), 4),
                        "mean": round(float(sample_df[col].mean()), 4),
                    }
            observation = {
                **{k: v for k, v in result.items() if k != "rows"},
                "first_rows": rows[:3],
                "last_rows": rows[-3:],
                "numeric_summary": numeric_summary,
                "hint": "Full dataset is loaded in df - use run_code for exact groupby/aggregations.",
            }

        obs_str = str(observation)[:1500]
        print(f"OBSERVATION: {obs_str[:350]}...")

        history.append(
            f"--- Step {iteration + 1} ---\n"
            f"THOUGHT: {thought[:300]}\n"
            f"ACTION: {action} {json.dumps(action_input, default=str)[:400]}\n"
            f"OBSERVATION: {obs_str}"
        )

        # Update active dataframe if a tool produced one
        new_df = try_create_dataframe(result)
        if new_df is not None:
            df = new_df
            print(f"DataFrame updated: {df.shape}")

        force_final = True

    return f"Max iterations ({max_iterations}) reached without a grounded final answer."


# ============================================================================
# 5. MAIN ENTRY POINT
# ============================================================================

def start_download_server(port: int = 8000) -> None:
    """Serve agent_outputs over HTTP so PDFs/charts can be downloaded from a browser."""
    import http.server
    import socketserver

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=OUTPUT_DIR, **kw)

    with socketserver.TCPServer(("127.0.0.1", port), Handler) as httpd:
        print(f"\nDownload server running at http://127.0.0.1:{port}/")
        print("Open that URL in your browser to download PDFs, charts, and reports.")
        print("Press Ctrl+C to stop.\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


def _is_pdf_request(text: str) -> bool:
    t = text.lower().strip()
    return bool(re.search(r"\b(pdf|downloadable|download|export)\b", t)) and any(
        w in t for w in ("pdf", "document", "download", "export")
    ) and len(t) < 60


def run_batch(config_path: str, max_iterations: int = 8) -> None:
    """Run a whole roster of clients from a JSON config, each with its own brand & folder."""
    global BRAND_NAME, OUTPUT_DIR
    old_brand, old_dir = BRAND_NAME, OUTPUT_DIR
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        clients = cfg.get("clients", cfg) if isinstance(cfg, dict) else cfg
        if not isinstance(clients, list) or not clients:
            print("Batch config must be a non-empty list of clients (or {\"clients\": [...]}).")
            return

        print(f"\nBATCH MODE: {len(clients)} client(s) from {config_path}")
        results = []
        for i, entry in enumerate(clients, 1):
            brand = str(entry.get("brand", "AY TECH"))
            slug = re.sub(r"[^a-z0-9]+", "_", brand.lower()).strip("_") or f"client_{i}"
            out = entry.get("outdir") or os.path.join("clients", slug)
            data_file = entry.get("file")
            if data_file:
                data_file = (data_file if os.path.isabs(data_file)
                             else os.path.join(BASE_DIR, data_file))
            pdf_name = entry.get("pdf") or f"{slug}_report.pdf"
            title = entry.get("title") or f"{brand} - Data Analysis Report"

            print(f"\n{'#'*70}\n# CLIENT {i}/{len(clients)}: {brand}  ->  {out}\n{'#'*70}")
            BRAND_NAME = brand
            set_output_dir(out)
            reset_memory()  # clean per-client slate on every batch run

            query = str(entry.get("query", "")).strip()
            if not query:
                query = f"Analyze the dataset, compute key metrics, save a chart and write a report"
            if entry.get("pdf_auto", True):
                query += (f" Then export a downloadable PDF document named '{pdf_name}' "
                          f"with title '{title}'.")

            answer = run_agent_loop(query, max_iterations=max_iterations,
                                    default_path=data_file)
            pdf_path = os.path.join(OUTPUT_DIR, pdf_name)
            results.append({
                "brand": brand, "outdir": OUTPUT_DIR,
                "pdf": pdf_path if os.path.exists(pdf_path) else None,
                "status": "ok" if os.path.exists(pdf_path) else "check output",
                "answer_preview": answer[:300],
            })
            print(f"  -> {brand}: {'PDF READY ' + pdf_path if os.path.exists(pdf_path) else 'no PDF (check output)'}")

        summary_path = os.path.join(BASE_DIR, "agent_outputs", "batch_summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, default=str)
        print(f"\nBATCH COMPLETE: {sum(r['status'] == 'ok' for r in results)}/{len(results)} PDFs ready")
        print(f"Summary saved: {summary_path}")
    finally:
        BRAND_NAME, OUTPUT_DIR = old_brand, old_dir


def main():
    # Windows terminals default to cp1252 and crash on emoji in live country columns
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    global BRAND_NAME, REDACT_PII
    args = sys.argv[1:]
    default_path = None
    max_iterations = 8
    interactive = False
    just_pdf = False
    serve = False
    show_memory = False
    clear_memory = False
    batch_file = None

    # Simple CLI flag parsing
    while args and args[0].startswith("--"):
        flag = args.pop(0)
        if flag == "--file" and args:
            default_path = args.pop(0)
        elif flag == "--max-iterations" and args:
            max_iterations = int(args.pop(0))
        elif flag == "--interactive":
            interactive = True
        elif flag == "--pdf":
            just_pdf = True
            if args and not args[0].startswith("--"):
                default_path = args.pop(0)  # reuse arg slot as optional PDF filename
        elif flag == "--share":
            serve = True
        elif flag == "--memory":
            show_memory = True
        elif flag == "--reset-memory":
            clear_memory = True
        elif flag == "--brand" and args:
            BRAND_NAME = args.pop(0)
        elif flag == "--outdir" and args:
            set_output_dir(args.pop(0))
        elif flag == "--redact":
            REDACT_PII = True
        elif flag == "--batch" and args:
            batch_file = args.pop(0)
        else:
            print(f"Unknown flag: {flag}")
            return

    print("""
================================================================================
   FROM-SCRATCH DATA ANALYSIS AGENT  (Gemini REST + Tool Loop)
   python agent.py "your query here"
   python agent.py --file sales.csv "analyze revenue"
   python agent.py --interactive
   python agent.py --pdf                 (download last run as PDF)
   python agent.py --share               (browser download server)
   python agent.py --brand "ACME" --outdir clients/acme --file sales.csv "..."
   python agent.py --batch clients.json   (multi-client white-label roster)
================================================================================
""")

    if batch_file:
        run_batch(batch_file, max_iterations=max_iterations)
        return

    if serve:
        start_download_server()
        return

    if clear_memory:
        reset_memory()
        print("Conversation memory cleared.")
        return

    if show_memory:
        print(memory_context(load_memory()))
        return

    if just_pdf:
        print(export_pdf(filename=default_path or "analysis_report.pdf"))
        return

    if interactive:
        print("Type 'exit' or 'quit' to stop. Type 'export pdf' after any run to download it.\n")
        while True:
            q = input("You> ").strip()
            if q.lower() in ("exit", "quit"):
                break
            if not q:
                continue
            if _is_pdf_request(q):
                print(export_pdf(filename=q if q.lower().endswith(".pdf") else "analysis_report.pdf"))
                continue
            print("\nQuery:", q)
            result = run_agent_loop(q, max_iterations=max_iterations, default_path=default_path)
            print("\n" + "="*50)
            print("FINAL RESULT")
            print("="*50)
            print(result)
            print("\nTip: type 'export pdf' to download this analysis as a PDF.")
        return

    q = " ".join(args).strip() if args else input("Enter your data analysis query: ").strip()
    if not q:
        print("No query provided. Exiting.")
        return

    print(f"\nQuery: {q}")
    print("Starting agent loop...")
    result = run_agent_loop(q, max_iterations=max_iterations, default_path=default_path)
    print("\n" + "="*50)
    print("FINAL RESULT")
    print("="*50)
    print(result)
    print("\nTip: run 'python agent.py --pdf' to download this analysis as a PDF.")


if __name__ == "__main__":
    main()