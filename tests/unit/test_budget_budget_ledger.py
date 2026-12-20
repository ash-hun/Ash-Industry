"""budget 의 BudgetLedger: 날짜별 합, 상한 판정, jsonl 재적재, 오늘 것만 남기는 다시 쓰기, guard 의 호출 비용 적기."""

import pytest

from ash_industry.core.budget.budget_ledger import BudgetLedger, day_of
from ash_industry.core.budget import budget_ledger as ledger_mod
from ash_industry.core.slash.cost_cmd import estimate_cost
from ash_industry.model_layer.model_types import Usage

DAY = 86_400.0


class Clock:
    def __init__(self, t: float = 1_700_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_spent_is_per_agent_and_per_day_and_exhausted_at_the_limit():
    clock = Clock()
    ledger = BudgetLedger(daily_usd=1.0, path=None, clock=clock)

    ledger.spend("main", 0.6)
    ledger.spend("studio", 0.1)
    assert ledger.exhausted("main") is None
    ledger.spend("main", 0.4)

    assert ledger.spent_today("main") == pytest.approx(1.0)
    assert ledger.exhausted("main") is not None and "main" in ledger.exhausted("main")
    assert ledger.exhausted("studio") is None
    clock.t += DAY
    assert ledger.spent_today("main") == 0.0 and ledger.exhausted("main") is None


def test_zero_limit_never_blocks_and_nonpositive_spend_is_ignored():
    ledger = BudgetLedger(daily_usd=0.0, path=None)
    ledger.spend("main", 5.0)
    ledger.spend("main", -1.0)

    assert ledger.exhausted("main") is None and ledger.spent_today("main") == 5.0


def test_reload_adds_only_todays_lines_and_skips_corrupt_ones(tmp_path):
    path = tmp_path / "spent.jsonl"
    clock = Clock()
    first = BudgetLedger(daily_usd=1.0, path=str(path), clock=clock)
    first.spend("main", 0.3)
    clock.t += DAY
    first.spend("main", 0.2)
    path.write_text(path.read_text() + "not json\n{\"ts\": 1}\n")

    reloaded = BudgetLedger(daily_usd=1.0, path=str(path), clock=clock)

    assert reloaded.spent_today("main") == pytest.approx(0.2)
    assert day_of(clock.t) != day_of(clock.t - DAY)


def test_rewrite_keeps_only_today(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger_mod, "REWRITE_LINES", 3)
    path = tmp_path / "spent.jsonl"
    clock = Clock()
    ledger = BudgetLedger(daily_usd=10.0, path=str(path), clock=clock)
    ledger.spend("main", 1.0)
    clock.t += DAY
    ledger.spend("main", 1.0)
    ledger.spend("studio", 1.0)

    assert len(path.read_text().splitlines()) == 2
    assert BudgetLedger(daily_usd=10.0, path=str(path), clock=clock).spent_today("main") == 1.0


async def test_guard_charges_the_estimated_cost_of_the_call():
    ledger = BudgetLedger(daily_usd=1.0, path=None)
    guard = ledger.guard("main")

    await guard.charge("claude-sonnet", Usage(input=1_000_000, output=0))

    assert ledger.spent_today("main") == pytest.approx(estimate_cost("claude-sonnet", 1_000_000, 0))
    assert guard.exhausted() is not None
