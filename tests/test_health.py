"""Financial rules should be explainable, reproducible and gap aware."""

import pytest

from app.services.health import analyse


def company(**overrides):
    doc = {
        "id": "OMXSTO:TEST_B",
        "venue": "OMXSTO",
        "currency": "SEK",
        "sector": "Industrials",
        "name": "Test",
        "source": "https://example.org",
        "annual": {
            "2025": {
                "total_revenue": 110,
                "oper_income": 15,
                "net_income": 11,
                "free_cash_flow": 8,
                "total_debt": 35,
                "total_assets": 100,
                "total_equity": 45,
                "total_current_assets": 20,
                "total_current_liabilities": 15,
                "total_cash_dividends_paid": -10,
            },
            "2024": {
                "total_revenue": 100,
                "net_income": 8,
                "total_debt": 30,
                "free_cash_flow": 12,
            },
        },
        "current": {
            "price_earnings_ttm": 20,
            "price_book_fq": 1,
            "return_on_invested_capital": 10,
        },
        "benchmarks": {
            "price_earnings_ttm": {"value": 20},
            "price_book_fq": {"value": 1},
        },
    }
    return {**doc, **overrides}


def titles(report):
    return {s["title"] for s in report["signals"]}


def test_investigations_use_actual_values_and_preserve_signed_cash():
    report = analyse(company())
    assert report["coverage"] == 100
    assert "Profit rising while free cash flow falls" in titles(report)
    assert "Growth with margin expansion" in titles(report)
    assert report["signals"][0]["title"] == "Dividends exceed free cash flow"
    assert report["signals"][0]["evidence"][0]["value"] == -10
    assert report["metrics"]["2025"]["Net margin"] == 10
    assert report["metrics"]["2025"]["Sales growth"] == 10
    assert report == analyse(company())


def test_scores_are_weighted_clipped_and_ignore_nonpositive_multiples():
    full = analyse(company())
    assert sum(group["weight"] for group in full["groups"]) == 100
    value = next(g for g in full["groups"] if g["name"] == "Valuation")
    assert value["score"] == 50
    result = analyse(
        company(current={"price_earnings_ttm": -2, "price_book_fq": 0.001})
    )
    valuation = next(g for g in result["groups"] if g["name"] == "Valuation")
    assert valuation["factors"][0]["points"] is None
    assert valuation["used"] == 7.5
    assert valuation["score"] == 100
    assert result["coverage"] == 87.5
    weighted = sum(
        sum((f["points"] or 0) * g["weight"] / len(g["factors"]) for f in g["factors"])
        for g in result["groups"]
    )
    assert result["score"] == round(weighted / result["coverage"], 1)


def test_missing_and_zero_are_distinct():
    empty = analyse(company(annual={}, current={}))
    assert empty["score"] is None and empty["coverage"] == 0 and not empty["signals"]
    missing = analyse(
        company(
            annual={
                "2025": {
                    "total_revenue": 0,
                    "net_income": 0,
                    "free_cash_flow": -1,
                    "total_cash_dividends_paid": 0,
                }
            }
        )
    )
    assert missing["score"] is None
    assert missing["metrics"]["2025"]["Net margin"] is None
    assert "Net loss" not in titles(missing)
    assert "Dividends exceed free cash flow" not in titles(missing)


@pytest.mark.parametrize(
    ("industry", "model"),
    [
        ("Major Banks", "Bank"),
        ("Real Estate Development", "Property"),
        ("Investment Banks/Brokers", "Financial"),
    ],
)
def test_sector_models(industry, model):
    report = analyse(company(sector="Finance", industry=industry))
    assert report["model"] == model
    assert sum(g["weight"] for g in report["groups"]) == 100
    if model != "Property":
        assert "Dividends exceed free cash flow" not in titles(report)
        assert not any(g["name"] == "Cash flow" for g in report["groups"])


def test_spotlight_model_is_separate_and_still_requires_coverage():
    report = analyse(company(venue="XSAT", current={}))
    assert "statements only" in report["model"]
    assert report["score"] is not None
    assert not any(g["name"] == "Valuation" for g in report["groups"])
    assert analyse(company(venue="XSAT", annual={}))["score"] is None


def test_gap_breaks_comparisons_and_loss_streak():
    years = {
        str(y): {"net_income": -1, "total_revenue": 100} for y in [2025, 2024, 2022]
    }
    result = analyse(company(annual=years))
    assert result["metrics"]["2024"]["Sales growth"] is None
    assert "2 consecutive" in result["signals"][0]["period"]
    years.pop("2024")
    result = analyse(company(annual=years))
    assert result["prior"] is None
    assert "consecutive" not in result["signals"][0]["period"]


def test_quarter_streak_requires_four_complete_adjacent_reports():
    quarters = [
        {"total_revenue": 100, "net_income": i + 1, "period": f"2025-Q{4 - i}"}
        for i in range(4)
    ]
    doc = company(quarters=quarters, quarterEnd="2025-Q4")
    name = "Three consecutive quarterly margin declines"
    assert name in titles(analyse(doc))
    quarters[-1]["period"] = "2024-Q4"
    assert name not in titles(analyse(doc))
    quarters[-1]["period"] = "2025-Q1"
    quarters[2]["total_revenue"] = 0
    assert name not in titles(analyse(doc))


def test_turnover_and_operating_cash_flow():
    doc = company()
    for year, value in (("2025", 3), ("2024", 6)):
        doc["annual"][year].update(
            receivables_turnover=value,
            cash_f_operating_activities=value,
            return_on_invested_capital=10 - value,
        )
    result = titles(analyse(doc))
    assert {
        "Slower receivables turnover",
        "Higher profit but lower operating cash flow",
        "Improving return on invested capital",
    } <= result
