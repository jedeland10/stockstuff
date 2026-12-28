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

## Cash flow

Open [Volvo B and Sandvik side by side](http://127.0.0.1:8000/analyser?id=OMXSTO%3AVOLV_B&id=OMXSTO%3ASAND&tab=cash-flow) or choose **Cash Flow** on any company. Use **+ Compare** for up to four listings. The URL preserves the active tab and selected listings. The top figures show the latest reported 12 months and the dates of the latest quarter and fiscal year. These periods can overlap.

Choose annual or quarterly bars for free cash flow, FCF per share, operating cash flow, capital spending, investing and financing flows, the change in cash or free cash flow margin. The table compares the selected metric across companies. Select a listing in the table dropdown to see the full statement. Capital expenditure is already included in investing cash flow. Negative amounts and zero are retained. The app charts cash amounts together only when currencies match. FCF margin allows a comparison across currencies.

Stock Analysis supplies up to five recent annual statements and 20 quarters where available. The archive can extend annual free cash flow to 20 years and supply quarters when a matching statement is unavailable. An asterisk marks archive rows. Providers can classify expenditures differently. Year-over-year changes require a positive prior figure from the same source and the same fiscal quarter or consecutive fiscal years. Quarter offsets such as Q−1 are excluded from cross-company charts when their dates are unknown.

If a trailing statement is missing, the app can add four consecutive quarters for each complete cash amount. It leaves per-share figures and margins blank in those totals. The previous 12 months use the four quarters preceding the latest four. That comparison requires eight consecutive periods, matching sources and the same closing date for the latest quarter and trailing statement. Rounding can cause a small difference from a separately published growth rate.

**Fair Value** displays the valuation feed's trailing cash flow and recent fiscal years above the editable assumptions. Open **Full cash flow history** and return to Fair Value to keep working on the same scenario.

After loading financials, `/api/research/{listing}/cash-flow` returns the trailing period, annual rows, quarters and source information. The API caches results per observation for one hour. PostgreSQL saves separate annual and quarterly responses in `cash_flow_history` for each listing and currency. Statements are reused for 12 hours and marked stale when a refresh fails.

## Competitors

Use **Competitors** to see a company's relative strengths, compare its profile with one highlighted peer, sort the heatmap by a metric and plot growth against P/E or debt against margin. The fiscal year selector affects statement ratios. Multiples and dividend yield use each listing's latest snapshot. **Competitive history** switches between reported ratios and percentile ranks. Expand the annual observations to see the sample behind each point.

The peer universe uses one saved observation per listing captured within the last 30 days. It refreshes in memory every 15 minutes. A fresh database needs the market-wide financial refresh above for broad coverage. The app excludes the selected company and groups common Class A/B and Series A/B suffixes by name. That rule can miss unusual share classes. **Closest peers** takes up to 20 industry matches, adding companies in the same sector when fewer than three match. Within each group, it prioritises the same analysis model, then the smallest absolute log difference in market value when both currencies match. Currency differences prevent size comparisons. Ratios remain comparable in principle, subject to accounting and business differences.

Use **Review peers and selection rules** to exclude individual companies. These exclusions follow the selected listing across the three valuation and comparison tabs until you leave them or reload. The sector statistics in **KPIs** use a separate, listing-weighted population.

Medians and percentiles need at least three valid observations for each metric. Ties count half. Lower debt ratios and lower positive valuation multiples rank higher. Other measures rank in ascending percentile order. Rank describes the distribution and does not establish investment quality. History uses today's surviving peer group, so results can change with group membership and coverage.

## Valuation

**Valuation** compares the current P/E, P/B, P/S, EV/EBITDA, P/FCF and dividend yield with previous fiscal years and the selected peers. Switch between 5, 10 and 20 fiscal years. These are windows ending at the latest available year. Some feeds cover only a few observations. The band spans the 25th to 75th percentiles. Historical percentile counts past figures below the current value, including half of ties. Premium or discount is current ÷ median − 1 and needs a positive median. Yield differences are measured in percentage points, including when the median yield is zero.

The explanation under each multiple compares the same peers on both measures. For example, the P/S comparison includes only peers reporting both current P/S and net margin for the selected company's latest fiscal year. This smaller sample can have a different median from the full group. The prompts suggest questions to check against company reports. For background, see [Damodaran on choosing comparable companies and interpreting multiples](https://pages.stern.nyu.edu/~adamodar/pdfiles/papers/multiples.pdf).

Stock Analysis supplies available ratios and per-share statements for a verified exchange, symbol and currency. Yahoo Finance supplies split-adjusted monthly closing prices without dividend adjustments for matching Stockholm SEK tickers. Where a fiscal close month is missing, the app infers it from the latest fiscal year and marks it with an asterisk. A dagger marks P/E calculated from monthly close and positive diluted EPS or market value estimated from that close and weighted average diluted shares. Weighted average share count can differ from actual shares outstanding at year end.

When a monthly close is unavailable, the fiscal table can show a Stock Analysis close marked ‡. This figure can reflect a different adjustment for distributions. The app excludes it from implied P/E, estimated market value and price decomposition. For a listing without a current snapshot price, Valuation and Fair Value can also show the provider's dated reference quote and multiples. The date comes from the quote and can be much older than the collection date.

**Price and earnings** uses the first and last matched observations with positive EPS. The price growth factor equals the EPS growth factor multiplied by the change factor in implied P/E. Dividends are excluded. The fiscal table shows the underlying values. These series can include backfilled or revised numbers and should not be used as evidence of what was known at the time.

After fetching financials, use `/api/research/{listing}/peers` and `/api/research/{listing}/valuation`. Historical inputs load on demand. The API caches results in memory for an hour and reuses a saved `valuation_history` observation for 12 hours. If every provider fails, the latest saved report for that listing and currency is marked stale. During a partial outage, a more complete report from the last seven days can be shown with a warning.

## Fair Value

The bear, base and bull cases are editable examples. Enter a cash flow per share, use the displayed starting figure or estimate it as sales per share × operating margin × assumed conversion to cash. The default uses trailing FCF per share, then price divided by positive trailing P/FCF, then annual FCF per share if available. A reported loss is retained. Non-positive starting cash flow leaves the DCF blank until a positive estimate is provided.

The model uses free cash flow per share as a proxy for cash available to shareholders. Check financing, dilution and exceptional investments, particularly for lenders and property companies. Each flow is discounted at the cost of equity. Terminal value uses the final forecast flow × (1 + terminal growth) ÷ (cost of equity − terminal growth). The model discounts this value to the present and makes no additional debt deduction. Terminal growth must be below the discount rate. The safety margin reduces only the displayed entry figure. See [Damodaran's overview of valuation methods](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/lectures/val.html) for the distinction between equity and firm cash flows.

**Reverse DCF** solves for the constant annual growth rate that fits the reference price, holding the remaining assumptions fixed. The search interval is −95% to 200%. Choose a sensitivity cell to apply that growth and discount rate. Other estimates use peer or historical P/E, P/B or P/FCF, constant dividend growth, and the Graham number. Review the inputs and sample counts before comparing results. These estimates depend on assumptions and share much of their source data.

**Save scenarios** stores all three cases, selected per-share inputs and the active DCF result in browser local storage for this listing and currency. Loading restores the assumptions. Peer and historical multiples still use the current data and current peer selection. Clearing site data removes saved scenarios.

## Verification

Run the offline provider and calculation tests with `python -m pytest tests/test_research.py tests/test_health.py tests/test_valuation.py tests/test_cashflow.py` after installing pytest. For the full suite, point `DATABASE_URL` at a test PostgreSQL database and run `python -m pytest`. Run `node --test frontend/tests/*.mjs` from the repository root with Node 22.18+ and `npm run check` and `npm run build` inside frontend.
