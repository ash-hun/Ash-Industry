"""[core] 에이전트별 하루 추정 비용을 jsonl 에 적고 상한에 닿으면 루프를 막는 guard 를 내주는 원장."""

import json
import time
from pathlib import Path
from datetime import datetime
from collections.abc import Callable

from ash_industry.agent_layer.turn_budget import TurnBudget
from ash_industry.core.slash.cost_cmd import estimate_cost
from ash_industry.model_layer.model_types import Usage
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 파일이 이 줄 수를 넘으면 오늘 것만 남기고 다시 쓴다
REWRITE_LINES = 20_000


def day_of(ts: float) -> str:
    """호출 시각이 속한 로컬 날짜. 상한은 날짜 단위로 센다. 순수 함수."""
    return datetime.fromtimestamp(ts).date().isoformat()


class BudgetLedger:
    """(날짜, 에이전트)별 추정 비용 합. 호출마다 한 줄 append 하고 기동 때 오늘 것만 더해 읽는다.

    상한 0 은 막지 않는다.
    """

    def __init__(self, daily_usd: float, path: str | None, clock: Callable[[], float] = time.time) -> None:
        self._daily = daily_usd
        self._path = Path(path).expanduser() if path else None
        self._clock = clock
        self._spent: dict[tuple[str, str], float] = {}
        self._lines = 0
        self._load()

    @property
    def daily_usd(self) -> float:
        return self._daily

    def spent_today(self, agent: str) -> float:
        return self._spent.get((day_of(self._clock()), agent), 0.0)

    def exhausted(self, agent: str) -> str | None:
        if self._daily <= 0:
            return None
        spent = self.spent_today(agent)
        if spent < self._daily:
            return None
        return f"{agent} 의 오늘 비용 ${spent:.2f} 가 하루 상한 ${self._daily:.2f} 에 닿았다"

    def spend(self, agent: str, usd: float) -> None:
        if usd <= 0:
            return
        now = self._clock()
        key = (day_of(now), agent)
        self._spent[key] = self._spent.get(key, 0.0) + usd
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now, "agent": agent, "usd": usd}) + "\n")
        self._lines += 1
        if self._lines >= REWRITE_LINES:
            self._rewrite(now)

    def guard(self, agent: str) -> "AgentBudget":
        return AgentBudget(self, agent)

    def _load(self) -> None:
        if self._path is None or not self._path.exists():
            return
        today = day_of(self._clock())
        with open(self._path, encoding="utf-8") as f:
            for line in f:
                self._lines += 1
                try:
                    record = json.loads(line)
                    day, agent, usd = day_of(float(record["ts"])), str(record["agent"]), float(record["usd"])
                except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                    continue
                if day == today:
                    self._spent[(day, agent)] = self._spent.get((day, agent), 0.0) + usd

    def _rewrite(self, now: float) -> None:
        """오늘 것만 남긴다. 지난 날의 합은 다시 쓰지 않는다(상한은 오늘만 본다)."""
        assert self._path is not None
        today = day_of(now)
        lines = [
            json.dumps({"ts": now, "agent": agent, "usd": usd}) + "\n"
            for (day, agent), usd in self._spent.items() if day == today
        ]
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text("".join(lines), encoding="utf-8")
        tmp.replace(self._path)
        self._lines = len(lines)


class AgentBudget(TurnBudget):
    """에이전트 하나에 묶인 guard. 루프가 모델을 부르기 전에 묻고 부른 뒤 적는다."""

    def __init__(self, ledger: BudgetLedger, agent: str) -> None:
        self._ledger = ledger
        self._agent = agent

    def exhausted(self) -> str | None:
        reason = self._ledger.exhausted(self._agent)
        if reason is not None:
            logger.info(f"[Budget] blocked: {reason}")
        return reason

    async def charge(self, model: str, usage: Usage) -> None:
        self._ledger.spend(self._agent, estimate_cost(model, usage.input, usage.output))
