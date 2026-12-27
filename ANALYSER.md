# Swedish company analyser

Open **Analyser** from the app sidebar or **Analyse & compare** on a Swedish stock. The initial selection is Volvo B. Search by company, ticker or instrument ID, filter by venue and compare up to four listings. The URL preserves the comparison, for example `/analyser?id=OMXSTO:VOLV_B&id=OMXSTO:ATCO_A`. Select a company chip to focus its analysis, news and history.

## Running locally with Colima

On a Mac with standalone Docker Compose, use `colima start` if Colima is stopped. The local, Git-ignored `docker-compose.override.yml` publishes the app on `127.0.0.1:8000`. Run `docker-compose up -d --build app` and open [the analyser](http://127.0.0.1:8000/analyser). This starts PostgreSQL as a dependency and skips the production HTTPS proxy. Use `docker-compose stop app db` to stop the services without deleting the database.

For a fresh checkout, create the local override before starting the app.

```yaml
services:
  app:
    ports:
      - "127.0.0.1:8000:8000"
```

## Running locally without Docker

The existing FastAPI application requires PostgreSQL. With a database configured in `DATABASE_URL`, run these commands from the repository root in an activated Python 3.12 environment.

```sh
python -m pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
python -m uvicorn app.main:app --port 8000
```

Open [the analyser](http://localhost:8000/analyser). The app creates the research tables on startup. No provider key is required. The external directory works with an empty stock database. Local snapshots require the follower's stored data.

## Data and coverage

- The TradingView Sweden scanner supplies Stockholm and NGM stock and depositary receipt listings, market data and financial statements. Stockholm includes listings the feed groups under OMXSTO. The feed does not distinguish every market segment. Currency follows each listing.
- Spotlight's company directory and company pages supply instrument IDs, market value, descriptions and published key numbers. Only year-labelled statements and explicit three-month quarters are used. Figures in millions are scaled to base units. Different statement currencies are omitted.
- The existing follower can supply a saved EUR snapshot for a missing or unavailable .ST listing. These records may include inactive instruments. A snapshot replaces the external figures as a set so values from different currencies never enter the same calculation.
- Stock Analysis supplies company profiles when available. Swedish Google News RSS headlines are filtered by name and linked to their publishers via Google News. Matches can be ambiguous and thinly covered companies may have no headlines.
- Public feeds can change format, rate-limit requests or omit data. The directory counts instruments, including multiple share classes. It is not an authoritative register. Check provider terms and data rights before redistribution.

The server caches directory sources for one hour, saved listings for 15 minutes, combined lookup results for one minute, financials and news for 15 minutes and profiles for one day. Caches are process local. The displayed market date comes from the source, independently of these fetch intervals.

## Reading the numbers

The year selector controls annual rows. Market snapshots, trailing metrics and the latest reported quarter retain their own dates. Fiscal years with the same label can have different closing months. A dash means unavailable. Calculated ratios require positive denominators. Annual changes require adjacent years. Three-year sales CAGR uses the two fiscal-year endpoints. Monetary gaps are suppressed across currencies and quarterly gaps across different reporting dates.

Sector medians use available Stockholm and NGM listings, including the selected company and separate share classes, with at least five observations for each metric. Percentage differences are in percentage points. The net profit breakdown uses the sales change times the previous margin plus current sales times the change in margin. This is an accounting identity. Suggested business drivers are hypotheses to check against company reports.

## Health analysis

Open **Analysis** for the selected listing. Expand a category to see each input, its unit, zero and full-score thresholds, and its individual points. Expand a signal for the period, figures and possible explanations. **Check coverage** separates missing inputs from evaluated checks. Browse listings to filter the latest saved assessments by model and signal severity. Sorting by score is most meaningful within one model and similar coverage.

Model 1.1 uses explicit research assumptions. A factor receives 100 × (value − zero threshold) / (full threshold − zero threshold), capped between 0 and 100. Lower-is-better measures use descending thresholds. Factors split a category’s weight equally. The score divides weighted points by the weight of the measured factors. Coverage below 60% suppresses the total. The score does not predict investment returns.

| Model | Category weights |
| --- | --- |
| Operating company | Profitability 20%, growth 20%, balance sheet 20%, valuation 15%, cash flow 15%, capital efficiency 10% |
| Bank and other financial | Profitability 30%, growth 20%, balance sheet 25%, valuation 25%. Bank equity and return thresholds differ from other financial companies. |
| Property | Profitability 20%, growth 15%, balance sheet 30%, valuation 20%, cash flow 15% |
| Spotlight statement-only | Profitability 30%, equity buffer 25%, liquidity 15%, asset efficiency 15%, growth 15%. Property thresholds differ. |
| Spotlight financial statement-only | Profitability 35%, equity buffer 35%, growth 30% |

The models use provider industry and sector labels. Book equity ratios cannot measure regulatory capital adequacy. Current valuation multiples use positive sector medians. Negative or missing multiples are excluded. Compare only similar business models. Cash-flow warnings use reported figures and absolute cash dividends. A turnover decline indicates slower receivables turnover, which may have several explanations. Multi-period checks need comparable observations. The scanner supplies quarter offsets, so Q−1 means the preceding reported quarter. Exact dates are used when provided.

## Financial archive

PostgreSQL stores versioned JSONB observations in `research_snapshots`, indexed by listing and capture time. Each observation contains the market and statement data used, its source, currency, dates, calculated metrics, score inputs, rule version, checks and evidence. **Saved observations** reopens the original analysis. Changed values for the same statement period are shown when the source and currency match. A change could reflect an FX conversion or provider correction. It does not by itself establish an issuer restatement. When a prior-year field is absent from the provider’s historical series, the archive can supply it from a previous snapshot of the same listing, source and currency. The report names those fields and the originating observation.

The first capture backfills available statements. Its observation date is the earliest time StockLens can claim to have seen them. The provider earnings date is recorded separately when supplied. Historical scores from before the first capture are unavailable. Avoid using backfilled values as contemporaneous data.

The existing 18:00 Europe/Stockholm fundamentals refresh also collects market-wide observations when the app is running. Opening a company saves newly fetched financials. An identical consecutive observation on the same UTC day is reused. Changed data or model versions create a new record. The latest stored observation is available if a live feed fails. There is no automatic deletion of older observations.

For a new database or an immediate refresh, run `docker-compose exec app python -m scripts.refresh_research` or `python -m scripts.refresh_research` from the repository root with the appropriate database configured. The command reports partial failures and preserves successful writes.

The API exposes the latest saved summary at `/api/research/health`, a listing timeline at `/api/research/{listing}/snapshots`, and the saved report at `/api/research/{listing}/snapshots/{id}`.

## Verification

Run the offline provider tests with `python -m pytest tests/test_research.py tests/test_health.py` after installing pytest. The full suite uses a test PostgreSQL database. Run `node --test frontend/tests/research.test.mjs` with Node 22.18+ and `npm run check` inside frontend.
