# SmartSpend — Smart Spending Intelligence

Track spending **per item** and **category** across **week / month / year**, import from **Excel, PDF, images, and APIs**, and use an **AI deal agent** to pay less in your country.

---

## How it works (architecture)

```
┌─────────────────┐     HTTP/JSON      ┌──────────────────────────────────┐
│  Streamlit UI   │ ◄─────────────────► │  FastAPI backend (Python)        │
│  (frontend/)    │                     │  • SQLite + SQLAlchemy           │
└─────────────────┘                     │  • Services + repositories       │
                                        └──────────────┬───────────────────┘
                                                       │
                    ┌──────────────────────────────────┼──────────────────────────┐
                    ▼                                  ▼                          ▼
            ┌───────────────┐              ┌─────────────────┐        ┌─────────────────┐
            │ Import engine │              │ Analytics       │        │ Deal / Advisor  │
            │ Classic + AI  │              │ week/month/year │        │ LangChain agents│
            └───────────────┘              └─────────────────┘        └─────────────────┘
```

1. **You add data** — manual entry, spreadsheet, receipt photo, PDF invoice, or REST API.
2. **Backend normalizes** — categories, items, amounts, dates stored in SQLite.
3. **Dashboard & Analytics** — aggregate by period, category, and item.
4. **AI Advisor** — rule-based coach on budget, trends, subscriptions, savings tips.
5. **Deal Finder** — LangChain agent compares your last 10 purchases to offers in your **selected country**.

---

## Import data — two extraction approaches

SmartSpend uses a **preview → edit → confirm** flow so nothing is saved until you approve.

| Mode | When to use | Technology | Needs API key? |
|------|-------------|------------|----------------|
| **Auto** (default) | Most users | Picks best path per file | Only for scanned receipts if Classic fails |
| **Classic** | Bank CSV/Excel, text PDFs, offline | pandas, PyMuPDF, pdfplumber, **RapidOCR** | No |
| **AI Vision** | Crumpled receipts, photos, scanned PDFs | **LangChain** + Gemini / OpenAI / Anthropic vision | Yes |

### Classic path (non-LLM, fast & private)

| File type | Steps |
|-----------|--------|
| **CSV / Excel** | Column detection (`amount`, `date`, optional `category`, `item`, `merchant`) |
| **PDF (text)** | PyMuPDF text → line parser; pdfplumber for **tables** |
| **PDF (scanned)** | Render pages → **RapidOCR** (onnxruntime, no Tesseract required) |
| **Image** | RapidOCR (Python ≤3.12) or Tesseract → receipt line parser |

### AI Vision path (LLM)

| File type | Steps |
|-----------|--------|
| **Image** | Image sent to vision model with structured JSON schema |
| **PDF** | Pages rendered to PNG (PyMuPDF) → multi-page vision prompt |

The model returns line items: `amount`, `date`, `item_name`, `merchant`, `category`, `confidence`.

Configure provider under **Global Settings** (same key as Deal Finder):

- **Gemini** — `gemini-3.5-flash` + Google AI Studio key  
- **OpenAI** — `gpt-4o-mini` (vision)  
- **Anthropic** — Claude Haiku (vision)

### Import API flow

```
POST /api/v1/imports/preview   ← upload file + mode (auto|classic|vision)
POST /api/v1/imports/commit    ← JSON body with reviewed rows
```

Legacy one-shot: `POST /imports/document`, `/pdf`, `/image`, `/excel`

---

## Deal Finder agent

1. Reads **Global Settings** → country, currency, locale, LLM key.  
2. Loads your **last 10 transactions**.  
3. LangChain structured output → retailers in **your country** with price **≤ what you paid**.  
4. Without API key → localized **fallback** retailers (e.g. Rema 1000 for Norway).

`POST /api/v1/deals/scan-recent?limit=10`

---

## AI Advisor

Rule-based engine (no LLM required) analyzes budget usage, category concentration, subscriptions, trends, and suggests quick wins. Optional overlap with Deal Finder CTAs.

`GET /api/v1/advisor/{period}`

---

## Quick start

```powershell
cd c:\Learn\2026\Curse
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Terminal 1 — API
cd backend
$env:PYTHONPATH = (Get-Location).Path
uvicorn app.main:app --reload --port 8000

# Terminal 2 — UI
cd frontend
streamlit run streamlit_app.py
```

Open **http://localhost:8501** → **Load demo data** (sidebar) → try **Import Data** or **Deal Finder**.

---

## Global Settings

| Setting | Purpose |
|---------|---------|
| **Country** | US, NO, GB, DE, IN, CA, AU, SE — currency & locale for deals/imports |
| **LLM provider + API key** | Powers **AI Vision import** and **Deal Finder** |
| **Monthly budget / income** | Dashboard, AI Advisor, budget bar |

Keys are stored in local SQLite (or `GOOGLE_API_KEY` / `OPENAI_API_KEY` in `.env`).

---

## LLM usage & avoiding 429 rate limits

SmartSpend uses **one batched Gemini call** per Deal Finder scan (not one call per item). Vision import sends **at most 2 PDF pages** per file, with images resized to reduce tokens.

| Guard | Default | Env override |
|-------|---------|--------------|
| Min seconds between LLM calls | 3s | `LLM_MIN_INTERVAL_SECONDS` |
| Response cache TTL | 1 hour | `LLM_CACHE_TTL_SECONDS` |
| Retries on 429 | 3 (backoff) | `LLM_MAX_RETRIES`, `LLM_RETRY_BASE_SECONDS` |
| Max PDF pages (vision) | 2 | `VISION_MAX_PDF_PAGES` |

**Logs** (backend console, logger `smartspend.llm`):

```
llm: call_start purpose=deal_scan provider=gemini attempt=1/3
llm: call_ok purpose=deal_scan duration_ms=2341
llm: cache_hit purpose=deal_scan
llm: rate_limited purpose=vision_pdf wait=4.0s attempt=1
```

**Tips**

- Use **Classic** import for CSV/Excel — zero LLM calls.
- **Auto** mode tries Classic/OCR before Vision.
- Deal Finder: leave **Force refresh** unchecked unless data changed.
- After 429, wait 60s; free tier is ~15 RPM on Gemini Flash.

---

## Configuration (`.env`)

```env
DATABASE_URL=sqlite:///./data/buckwise.db
GOOGLE_API_KEY=          # Gemini — vision import + deals
OPENAI_API_KEY=          # Optional
ANTHROPIC_API_KEY=       # Optional
TESSERACT_CMD=           # Optional Classic OCR fallback (Windows path to tesseract.exe)
```

Copy from `.env.example`.

---

## Spreadsheet template

`sample_data/expenses_template.csv`:

| Column | Required |
|--------|----------|
| amount | Yes |
| date | Yes |
| category, item, merchant, notes, quantity | Optional |

---

## Project layout

```
backend/app/
  api/routes/       # REST endpoints
  services/
    classic_import_extractor.py   # Non-LLM pipelines
    vision_import_extractor.py    # LangChain vision
    import_service.py             # Orchestrator (auto/classic/vision)
    deal_agent.py                 # Deal Finder
    advisor_service.py            # AI Advisor
  models/           # SQLAlchemy
frontend/           # Streamlit UI
sample_data/        # CSV template
```

---

## API docs

**http://127.0.0.1:8000/docs** (with backend running)

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Import finds 0 rows | Try **AI Vision** mode or a clearer photo |
| Vision errors | Set Gemini/OpenAI key in Global Settings |
| Classic image fails on **Python 3.13+** | Use **AI Vision** import (RapidOCR needs onnxruntime wheels) |
| Classic image on **Python 3.12** | `pip install -r requirements-ocr.txt` or install [Tesseract](https://github.com/tesseract-ocr/tesseract) |
| Deal scan slow | Normal for LLM; Classic import is local-only |
| Port 8000 in use | Stop other uvicorn or change port |





Option 1 — Only demo rows (keep your real data)
Stop the backend (Ctrl+C in the API terminal), then run SQL on the SQLite file.

Database path (default, when you start the API from backend/):

c:\Learn\2026\Curse\backend\data\buckwise.db

In PowerShell:

cd c:\Learn\2026\Curse\backend
sqlite3 .\data\buckwise.db "DELETE FROM expenses WHERE merchant = 'Demo Store';"
If sqlite3 isn’t installed, use Python from the project venv:

cd c:\Learn\2026\Curse
.\.venv\Scripts\python.exe -c "
import sqlite3
p = r'backend\data\buckwise.db'
con = sqlite3.connect(p)
cur = con.execute(\"DELETE FROM expenses WHERE merchant = 'Demo Store'\")
print('deleted', cur.rowcount, 'rows')
con.commit()
con.close()
"
Restart the backend and refresh Streamlit. Categories and settings stay; only those demo transactions go away.

Option 2 — Wipe everything (fresh start)
Use this only if you don’t need any transactions, imports, deal watches, or settings.

Stop backend and Streamlit.
Delete the database file:
Remove-Item -Force c:\Learn\2026\Curse\backend\data\buckwise.db
Start backend again — it recreates an empty DB and re-adds default categories (not demo expenses).
Don’t click Load demo data unless you want the samples back.
Option 3 — API (one expense at a time)
The API supports DELETE /api/v1/expenses/{id}, but the Transactions page only lists rows — there’s no delete UI yet. You’d list IDs from GET /api/v1/expenses and delete each demo id manually (e.g. with curl or the API docs at http://127.0.0.1:8000/docs). That’s tedious for 8 rows; Option 1 is easier.

What demo data is not
Load demo data only adds sample expenses when the DB had no expenses yet.
Default categories (Groceries, Dining, etc.) are added on backend startup; they aren’t removed by deleting demo expenses.
Your own imports and manual entries are not tagged Demo Store, so Option 1 won’t touch them.



[
  {
    "index": 0,
    "role": "human",
    "content": [
      {
        "type": "text",
I response for all pages shown.\nRules: amount, spent_on (YYYY-MM-DD), item_name,merchant, category_name, notes, confidence 0-1.\nFor each line item set category_name to the best matching budget category (required when possible).\nSkip subtotal/tax/tip lines. Max 30 line items.\nAllowed category_name values (use exact spelling): Dining, Entertainment, Groceries, Health, Shopping, Subscriptions, Transport,Utilities.\nFile: receipt.png\nPages in this request: 1"
      },
      {
        "type": "image_url",
        "data_uri_header": "data:image/jpeg;base64",
        "base64_chars": 143608
      }
    ]
  }
]



[
  {
    "index": 0,
    "role": "system",
    "content": "You are a deal-hunting agent. ONE response for ALL transactions below.\nFor each expense id return up to 3 deals (not 4) where price <= unit_price.\nUse local retailers for the country. Keep URLs short and plausible."
  },
  {
    "index": 1,
    "role": "human",
    "content": "Country: Norway (NO)\nCurrency: NOK\nRetailers: Rema 1000, Kiwi, Coop, Elkjøp, Komplett\n\nTransactions:\n- id=5 item='Jordbær 500g import' category='Groceries' paid_total=39.9 unit_price=39.9 date=2026-05-28\n- id=4 item='Lettmelk 1% laktosefri 1l tine' category='Groceries' paid_total=29.9 unit_price=29.9 date=2026-05-28\n- id=3 item='Bananer bama' category='Groceries' paid_total=34.8 unit_price=34.8 date=2026-05-28\n- id=2 item='Kylling vingeklubber grillet 700g prior' category='Groceries' paid_total=71.9 unit_price=71.9 date=2026-05-28\n- id=1 item='Helmelk 1,75l tine' category='Groceries' paid_total=36.4 unit_price=36.4 date=2026-05-28"
  }
]




 real analysis
Backend (AnalyticsService.deep_analysis) computes from your transactions:

Analysis	What it measures
Category trends
Each category vs previous period (% change)
Daily burn rate
Avg spend/day, projected period total, budget runway
Outlier detection
Transactions >2.5× period average
Merchant concentration
Top merchants by spend share
Weekday vs weekend
Spending pattern and "weekend premium"
Transaction stats
Avg, median, largest purchase
Insights are now data-backed, e.g.:

"Groceries surged +45% — up from $120 to $174"
"Daily burn: $47/day — budget runway ~8 days"
"KIWI Nyborg = 38% of spend across 6 visits"
"Large purchase: $189 — 340% above period average"
LLM narrative (optional) — if you have an API key configured, the headline/summary is generated from the structured analytics payload (actual categories, amounts, trends). Without a key, it uses a computed narrative from the same data. You'll see "Computed from your transactions" or "LLM-enhanced narrative" at the top.

Updated UI — 3 tabs
Analysis — spending chart, category donut, trend table, merchants, outliers, burn/forecast metrics
Insights — ranked cards tied to computed findings
Actions — concrete next steps from your data
Restart the backend and refresh Streamlit to load the changes. With demo data loaded, you should see category trends, daily burn, and merchant breakdown on the Analysis tab.

If you want to go further, natural next steps would be: month-over-month category budgets, anomaly alerts, or forecast charts (projected spend line). Say which you'd like and we can add it.


llm: prompt purpose=advisor_narrative
[
  {
    "index": 0,
    "role": "system",
    "content": "You are a personal finance analyst. Write concise, specific summaries using ONLY the numbers provided. No generic advice. Reference actual category names, percentages, and dollar amounts."
  },
  {
    "index": 1,
    "role": "human",
    "content": "{\n  \"period\": \"month\",\n  \"health_label\": \"Excellent\",\n  \"total_spent\": 212.9,\n  \"budget_used_pct\": 2.129,\n  \"savings_rate_pct\": 99.52688888888889,\n  \"vs_previous_period_pct\": null,\n  \"top_categories\": [\n    {\n      \"name\": \"Groceries\",\n      \"total\": 212.9,\n      \"change_pct\": 100.0\n    }\n  ],\n  \"top_merchants\": [\n    {\n      \"name\": \"KIWI Nyborg\",\n      \"total\": 212.9,\n      \"share_pct\": 100.0\n    }\n  ],\n  \"daily_burn\": 7.1,\n  \"avg_transaction\": 42.58,\n  \"outlier_count\": 0,\n  \"weekend_premium_pct\": null\n}"
  }
]




each image was sent in its own API call, so the LLM only ever saw one image per request. Two uploads meant two separate vision calls — and you’d often only notice data from one.

What changed

Batch vision on the backend — Multiple images are now combined into one LLM request (same pattern as multi-page PDFs). The prompt explicitly says each image is a separate receipt and asks for line items from all of them.

New /imports/preview-batch endpoint — Accepts multiple files in one request and routes image batches through extract_images_batch().

Frontend uses batch API — When you select 2+ files, the app calls import_preview_batch instead of looping one file at a time.

Unique upload paths — Files are saved with a UUID prefix so two files with the same name (e.g. IMG_001.jpg) no longer overwrite each other on disk.

In the logs you should now see one llm: call_start with two image parts (base64_chars entries) when uploading two receipts in Vision or Auto mode.

Restart the backend and refresh Streamlit, then try two images again. If you’re testing with Force new LLM extraction checked, that will bypass cache and force a fresh batched call.


[
  {
    "index": 0,
    "role": "human",
    "content": [
      {
        "type": "text",
        "text": "Extract purchase line items from this receipt/invoice image or document.\nReturn JSON only via the schema. One API response for all pages or images shown.\nWhen multiple images are attached, each image is a separate receipt — extract line items from every image.\nRules: amount, spent_on (YYYY-MM-DD), item_name, merchant, category_name, notes, confidence 0-1.\nFor each line item set category_name to the best matching budget category (required when possible).\nSkip subtotal/tax/tip lines. Max 30 line items per receipt.\nAllowed category_name values (use exact spelling): Dining, Entertainment, Groceries, Health, Shopping, Subscriptions, Transport, Utilities.\nFiles (one receipt per image): b94f779b3d_Screenshot 2026-05-30 185943.png, 93ee29051c_Screenshot 2026-05-30 190008.png\nImages in this request: 2"
      },
      {
        "type": "image_url",
        "data_uri_header": "data:image/jpeg;base64",
        "base64_chars": 79412
      },
      {
        "type": "image_url",
        "data_uri_header": "data:image/jpeg;base64",
        "base64_chars": 47732
      }
    ]
  }
]

