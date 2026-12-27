"""Deterministic, versioned financial analysis. All ratios use like-period inputs."""

import itertools
from math import isfinite

VERSION = "1.1"


def ratio(a, b, scale=1):
    if a is None or b is None or b <= 0:
        return None
    value = a / b * scale
    return value if isfinite(value) else None


def growth(a, b):
    return ratio(a - b, b, 100) if a is not None and b is not None else None


def difference(a, b):
    return a - b if a is not None and b is not None else None


def annual_metrics(v, prev):
    def percent(key):
        return ratio(v.get(key), v.get("total_revenue"), 100)

    return {
        "Sales growth": growth(v.get("total_revenue"), prev.get("total_revenue")),
        "Net margin": percent("net_income"),
        "Gross margin": percent("gross_profit"),
        "Operating margin": percent("oper_income"),
        "Free cash flow margin": percent("free_cash_flow"),
        "Cash conversion": ratio(v.get("free_cash_flow"), v.get("net_income"), 100),
        "Debt / assets": ratio(v.get("total_debt"), v.get("total_assets"), 100),
        "Equity / assets": ratio(v.get("total_equity"), v.get("total_assets"), 100),
        "Profit / closing assets": ratio(
            v.get("net_income"), v.get("total_assets"), 100
        ),
        "Net debt / EBITDA": ratio(v.get("net_debt"), v.get("ebitda")),
        "Current ratio": ratio(
            v.get("total_current_assets"), v.get("total_current_liabilities")
        ),
        "Asset turnover": ratio(v.get("total_revenue"), v.get("total_assets")),
    }


def model_for(company):
    industry = (company.get("industry") or "").lower()
    sector = (company.get("sector") or "").lower()
    if "real estate" in industry or "real estate" in sector:
        return "Property"
    if industry.endswith("banks") or "banking" in industry:
        return "Bank"
    if sector in {"finance", "financial services", "financials"}:
        return "Financial"
    return "Operating company"


def scorecard(company, metrics, model):
    # Each tuple is a measure and the values earning zero and 100 points.
    # Anchors are judgment calls, not fitted predictions.
    current = company["current"]
    inputs = {k: (v, "%") for k, v in metrics.items()}
    for key in ["Net debt / EBITDA", "Current ratio", "Asset turnover"]:
        inputs[key] = (metrics[key], "×")
    inputs["ROE · current"] = (current.get("return_on_equity"), "%")
    inputs["ROIC · current"] = (current.get("return_on_invested_capital"), "%")
    for key, label in [("price_earnings_ttm", "P/E"), ("price_book_fq", "P/B")]:
        multiple = current.get(key)
        benchmark = company.get("benchmarks", {}).get(key, {})
        median = benchmark.get("value")
        if multiple is not None and multiple > 0 and median is not None and median > 0:
            inputs[label + " / sector median"] = (multiple / median, "×")
    pe = ("P/E / sector median", 1.5, 0.5)
    pb = ("P/B / sector median", 1.5, 0.5)
    roe = ("ROE · current", 0, 20)
    growth_rule = ("Sales growth", -10, 20)
    if model in ("Bank", "Financial"):
        # Deposits and lending make industrial leverage and FCF thresholds inappropriate.
        bank = model == "Bank"
        rules = [
            (
                "Profitability",
                30,
                [roe, ("Profit / closing assets", 0, 1.5 if bank else 5)],
            ),
            ("Growth", 20, [growth_rule]),
            (
                "Balance sheet",
                25,
                [("Equity / assets", 3 if bank else 5, 10 if bank else 35)],
            ),
            ("Valuation", 25, [pb, pe]),
        ]
    elif model == "Property":
        rules = [
            ("Profitability", 20, [("Operating margin", 0, 60)]),
            ("Growth", 15, [growth_rule]),
            (
                "Balance sheet",
                30,
                [("Debt / assets", 75, 25), ("Equity / assets", 15, 55)],
            ),
            ("Valuation", 20, [pb]),
            ("Cash flow", 15, [("Free cash flow margin", -10, 25)]),
        ]
    else:
        rules = [
            (
                "Profitability",
                20,
                [("Net margin", -5, 20), ("Operating margin", 0, 20)],
            ),
            ("Growth", 20, [growth_rule]),
            (
                "Balance sheet",
                20,
                [("Debt / assets", 65, 10), ("Current ratio", 0.6, 2)],
            ),
            ("Valuation", 15, [pe, pb]),
            (
                "Cash flow",
                15,
                [("Free cash flow margin", -5, 15), ("Cash conversion", 0, 100)],
            ),
            (
                "Capital efficiency",
                10,
                [("ROIC · current", 0, 20), ("Asset turnover", 0, 1.5)],
            ),
        ]
    if company.get("venue") == "XSAT":
        # Spotlight publishes key numbers rather than a full cash-flow statement.
        # Keep these assessments visibly separate from the full model.
        rules = [
            (
                "Profitability",
                30,
                [
                    ("Profit / closing assets", -5, 10),
                    ("Operating margin", 0, 60 if model == "Property" else 20),
                ],
            ),
            ("Equity buffer", 25, [("Equity / assets", 15, 55)]),
            ("Liquidity", 15, [("Current ratio", 0.6, 2)]),
            (
                "Asset efficiency",
                15,
                [("Asset turnover", 0, 0.2 if model == "Property" else 1.5)],
            ),
            ("Growth", 15, [growth_rule]),
        ]
        if model == "Financial":
            rules = [
                ("Profitability", 35, [("Profit / closing assets", 0, 5)]),
                ("Equity buffer", 35, [("Equity / assets", 5, 35)]),
                ("Growth", 30, [growth_rule]),
            ]
        model += " · statements only"
    groups = []
    total = coverage = 0
    for name, weight, checks in rules:
        factors = []
        scores = []
        for label, low, high in checks:
            value, unit = inputs.get(label, (None, "×"))
            points = None
            if value is not None:
                points = round(100 * min(1, max(0, (value - low) / (high - low))), 2)
                scores.append(points)
            factors.append(
                {
                    "label": label,
                    "value": value,
                    "unit": unit,
                    "low": low,
                    "high": high,
                    "points": points,
                }
            )
        effective = weight * len(scores) / len(checks)
        score = sum(scores) / len(scores) if scores else None
        total += (score or 0) * effective
        coverage += effective
        groups.append(
            {
                "name": name,
                "weight": weight,
                "used": effective,
                "score": round(score, 1) if score is not None else None,
                "factors": factors,
            }
        )
    return {
        "model": model,
        "score": round(total / coverage, 1) if coverage >= 60 else None,
        "coverage": round(coverage, 1),
        "groups": groups,
    }


def continuous(quarters):
    """Check explicit dates for gaps. Scanner offsets retain missing rows as nulls."""
    if all(q.get("period") == f"Q−{i}" for i, q in enumerate(quarters[1:], 1)):
        return True

    def index(label):
        year, period = label.split("-")[:2]
        return int(year) * 4 + (
            int(period[1:]) - 1 if period.startswith("Q") else (int(period) - 1) // 3
        )

    try:
        start = index(quarters[0]["period"])
        return all(index(q["period"]) == start - i for i, q in enumerate(quarters))
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def analyse(company):
    annual = company["annual"]
    years = sorted(annual, reverse=True)
    year = years[0] if years else None
    prior = str(int(year) - 1) if year else ""
    current = annual.get(year, {})
    last = annual.get(prior, {})
    history = {
        y: annual_metrics(annual[y], annual.get(str(int(y) - 1), {})) for y in years
    }
    m = history.get(year, annual_metrics({}, {}))
    model = model_for(company)
    financial = model in ("Bank", "Financial")
    signals = []
    findings = []
    checks = []

    def evidence(label, now, before=None, unit=None):
        return {
            "label": label,
            "value": now,
            "previous": before,
            "unit": unit or company.get("currency") or "",
        }

    def amounts(*pairs):
        return [
            evidence(label, current.get(key), last.get(key)) for label, key in pairs
        ]

    def measured(key):
        return evidence(key, m[key], history.get(prior, {}).get(key), "%")

    def check(title, severity, items, reason, trigger, period=None):
        valid = trigger is not None
        checks.append({"title": title, "available": valid})
        if trigger:
            signals.append(
                {
                    "title": title,
                    "severity": severity,
                    "evidence": items,
                    "reason": reason,
                    "period": period or f"FY {year}",
                }
            )

    margin = m["Net margin"]
    delta = difference(margin, history.get(prior, {}).get("Net margin"))
    sales = m["Sales growth"]
    if delta is not None and sales is not None:
        gross = difference(m["Gross margin"], history[prior]["Gross margin"])
        reason = "Check overhead, interest and taxation against the prior year."
        if gross is not None and delta * gross > 0:
            reason = "Gross margin moved in the same direction. Pricing, product mix or direct costs may explain part of the change."
        if delta == 0:
            reason = "The business kept the same share of revenue as profit."
        findings.append(
            {
                "title": f"Sales {sales:+.1f}% · net margin {delta:+.1f} pp",
                "reason": reason,
                "evidence": [
                    *amounts(("Revenue", "total_revenue"), ("Profit", "net_income")),
                    measured("Net margin"),
                    measured("Gross margin"),
                ],
            }
        )
    profit = current.get("net_income")
    fcf = current.get("free_cash_flow")
    debt = current.get("total_debt")
    equity = current.get("total_equity")
    profit_change = difference(profit, last.get("net_income"))
    debt_change = difference(debt, last.get("total_debt"))
    cash_change = difference(fcf, last.get("free_cash_flow"))
    check(
        "Net loss",
        "High",
        amounts(("Net income", "net_income")),
        "Net income is below zero. Separate recurring expenses from one-off write-downs.",
        profit < 0 if profit is not None else None,
    )
    check(
        "Non-positive equity",
        "High",
        amounts(("Equity", "total_equity")),
        "Reported equity is zero or negative. Review losses, write-downs and financing needs.",
        equity <= 0 if equity is not None else None,
    )
    check(
        "Net margin down at least 2 pp",
        "Watch",
        [measured("Net margin")],
        "A smaller share of sales reached the bottom line. Compare operating costs, interest and tax.",
        delta <= -2 if delta is not None else None,
    )
    check(
        "Growth with margin expansion",
        "Positive",
        [measured("Sales growth"), measured("Net margin")],
        "Both sales and net margin increased. Operating leverage or pricing may have helped.",
        sales > 0 and delta > 0 if sales is not None and delta is not None else None,
    )
    if not financial and m["Current ratio"] is not None:
        check(
            "Current liabilities exceed current assets",
            "Watch",
            amounts(
                ("Current assets", "total_current_assets"),
                ("Current liabilities", "total_current_liabilities"),
            ),
            "Current assets are below obligations due within a year. Check payment terms, refinancing and cash inflows.",
            m["Current ratio"] < 1,
        )
    if financial:
        if m["Equity / assets"] is not None:
            findings.append(
                {
                    "title": f"Book equity funds {m['Equity / assets']:.1f}% of assets",
                    "reason": "Compare the funding mix and loan quality. A book equity ratio cannot establish regulatory capital adequacy.",
                    "evidence": amounts(
                        ("Equity", "total_equity"), ("Assets", "total_assets")
                    ),
                }
            )
        equity_change = difference(
            m["Equity / assets"], history.get(prior, {}).get("Equity / assets")
        )
        check(
            "Equity share down at least 1 pp",
            "Watch",
            [measured("Equity / assets")],
            "Asset growth or reduced book equity may explain the smaller cushion.",
            equity_change <= -1 if equity_change is not None else None,
        )
    else:
        if profit is not None and fcf is not None:
            findings.append(
                {
                    "title": "Cash generation vs earnings",
                    "evidence": amounts(
                        ("Free cash flow", "free_cash_flow"),
                        ("Net income", "net_income"),
                        ("Operating cash flow", "cash_f_operating_activities"),
                        ("Capital expenditure", "capital_expenditures"),
                    ),
                    "reason": "Free cash flow trails net income. Check investment and working capital needs."
                    if fcf < profit
                    else "Free cash flow matched or exceeded net income. Check whether working capital releases were temporary.",
                }
            )
        if m["Debt / assets"] is not None:
            findings.append(
                {
                    "title": f"Debt equals {m['Debt / assets']:.1f}% of assets",
                    "evidence": [
                        *amounts(("Debt", "total_debt"), ("Assets", "total_assets")),
                        measured("Debt / assets"),
                    ],
                    "reason": "Check refinancing dates and borrowing costs. Asset revaluations can also change the ratio."
                    if model == "Property"
                    else "Review financing terms and cash generation alongside the debt balance.",
                }
            )
        check(
            "Rising debt and falling profit",
            "High",
            amounts(("Debt", "total_debt"), ("Profit", "net_income")),
            "Debt increased while earnings fell. Check financing costs and acquisition spending.",
            debt_change > 0 and profit_change < 0
            if debt_change is not None and profit_change is not None
            else None,
        )
        check(
            "Profit rising while free cash flow falls",
            "Watch",
            amounts(("Profit", "net_income"), ("Free cash flow", "free_cash_flow")),
            "Profit rose but free cash flow declined. Check working capital and capital expenditure.",
            profit_change > 0 and cash_change < 0
            if profit_change is not None and cash_change is not None
            else None,
        )
        check(
            "Profit without positive free cash flow",
            "High",
            amounts(("Profit", "net_income"), ("Free cash flow", "free_cash_flow")),
            "Profits did not translate into positive free cash flow. Investment or delayed collections may explain the gap.",
            profit > 0 and fcf <= 0 if profit is not None and fcf is not None else None,
        )
        payout = current.get("total_cash_dividends_paid")
        check(
            "Dividends exceed free cash flow",
            "High",
            amounts(
                ("Cash dividends", "total_cash_dividends_paid"),
                ("Free cash flow", "free_cash_flow"),
            ),
            "Absolute cash distributions exceeded free cash flow. Check cash reserves and new borrowing.",
            abs(payout) > 0 and abs(payout) > fcf
            if payout is not None and fcf is not None
            else None,
        )
        check(
            "Negative free cash flow",
            "Watch",
            amounts(("Free cash flow", "free_cash_flow")),
            "Outflows exceeded cash generated after investment. Check whether spending is temporary.",
            fcf < 0 if fcf is not None else None,
        )
        check(
            "Debt reduced with positive cash flow",
            "Positive",
            amounts(("Debt", "total_debt"), ("Free cash flow", "free_cash_flow")),
            "Debt fell and free cash flow was positive. Check whether asset sales also helped.",
            debt_change < 0 and fcf > 0
            if debt_change is not None and fcf is not None
            else None,
        )
        operating_change = difference(
            current.get("cash_f_operating_activities"),
            last.get("cash_f_operating_activities"),
        )
        check(
            "Higher profit but lower operating cash flow",
            "Watch",
            amounts(
                ("Net income", "net_income"),
                ("Operating cash flow", "cash_f_operating_activities"),
            ),
            "Operating cash flow fell despite higher profit. Check customer payments, inventory and supplier timing.",
            profit_change > 0 and operating_change < 0
            if profit_change is not None and operating_change is not None
            else None,
        )
        turnover_change = difference(
            current.get("receivables_turnover"), last.get("receivables_turnover")
        )
        check(
            "Slower receivables turnover",
            "Watch",
            [
                evidence(
                    "Receivables turnover",
                    current.get("receivables_turnover"),
                    last.get("receivables_turnover"),
                    "×",
                )
            ],
            "Sales per unit of average receivables fell. Slower collections or changing payment terms may explain the decline.",
            turnover_change < 0 if turnover_change is not None else None,
        )
        roic = difference(
            current.get("return_on_invested_capital"),
            last.get("return_on_invested_capital"),
        )
        check(
            "Improving return on invested capital",
            "Positive",
            [
                evidence(
                    "ROIC",
                    current.get("return_on_invested_capital"),
                    last.get("return_on_invested_capital"),
                    "%",
                )
            ],
            "Return on invested capital rose. Check operating earnings and the capital base separately.",
            roic > 0 if roic is not None else None,
        )
        if company.get("venue") == "XSAT" and m["Equity / assets"] is not None:
            findings.append(
                {
                    "title": f"Equity funds {m['Equity / assets']:.1f}% of assets",
                    "evidence": amounts(
                        ("Equity", "total_equity"),
                        ("Assets", "total_assets"),
                        ("Current assets", "total_current_assets"),
                        ("Current liabilities", "total_current_liabilities"),
                    ),
                    "reason": "Review the equity cushion and near-term obligations together. A balance sheet alone cannot establish how much cash operations generate.",
                }
            )
    series = company.get("quarters", [])
    quarters = series[:4]
    margins = [
        ratio(q.get("net_income"), q.get("total_revenue"), 100) for q in quarters
    ]
    end = company.get("quarterEnd")
    if len(series) >= 5 and end and continuous(series[:5]):
        now, old = series[0], series[4]
        quarterly_growth = growth(now.get("total_revenue"), old.get("total_revenue"))
        old_margin = ratio(old.get("net_income"), old.get("total_revenue"), 100)
        change = difference(margins[0], old_margin)
        if quarterly_growth is not None and change is not None:
            findings.insert(
                0,
                {
                    "title": f"Quarter ending {end} · sales {quarterly_growth:+.1f}% YoY",
                    "evidence": [
                        evidence(
                            "Revenue",
                            now.get("total_revenue"),
                            old.get("total_revenue"),
                        ),
                        evidence("Net margin", margins[0], old_margin, "%"),
                    ],
                    "reason": f"Compared with four quarters earlier, net margin changed by {change:+.1f} percentage points. Check pricing, cost trends and contract timing.",
                },
            )
    check(
        "Three consecutive quarterly margin declines",
        "Watch",
        [evidence(q["period"], v, None, "%") for q, v in zip(quarters, margins)],
        "Net margin fell at each of the last three transitions. Check seasonality using the same quarter last year.",
        all(a < b for a, b in itertools.pairwise(margins))
        if end
        and len(margins) == 4
        and continuous(quarters)
        and all(v is not None for v in margins)
        else None,
        f"Four quarters ending {end}",
    )
    for signal in signals:
        key = {
            "Net loss": "net_income",
            "Negative free cash flow": "free_cash_flow",
        }.get(signal["title"])
        if key and year:
            count = 0
            while (
                value := annual.get(str(int(year) - count), {}).get(key)
            ) is not None and value < 0:
                count += 1
            if count > 1:
                signal["period"] = (
                    f"FY {int(year) - count + 1}–{year} · {count} consecutive reported years"
                )
    order = {"High": 0, "Watch": 1, "Positive": 2}
    signals.sort(key=lambda s: order[s["severity"]])
    return dict(
        version=VERSION,
        year=year,
        prior=prior if prior in annual else None,
        metrics=history,
        findings=findings,
        checks=checks,
        signals=signals,
        **scorecard(company, m, model),
    )
