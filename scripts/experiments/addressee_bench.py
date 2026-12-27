"""[scripts] 이어 들은 말이 에이전트에게 한 말인지 가리는 모델을 지어낸 한국어 사례로 잰다."""

import json
import time
import asyncio
import argparse
from typing import Any
from pathlib import Path

from ash_industry.voice.addressee_service import INSTRUCTIONS, payload
from ash_industry.model_layer.local_model import LocalModel

CASES = Path(__file__).with_name("addressee_cases.json")


async def measure(model: LocalModel, cases: list[dict[str, Any]]) -> dict[str, object]:
    missed: list[str] = []
    answered: list[str] = []
    times: list[float] = []
    unknown = 0
    for case in cases:
        started = time.perf_counter()
        mine = await model.ask(INSTRUCTIONS, payload(case["said"], case["heard"]))
        times.append(time.perf_counter() - started)
        unknown += mine is None
        # 서비스는 모름을 에이전트에게 한 말로 본다
        if case["mine"] and mine is False:
            missed.append(case["heard"])
        elif not case["mine"] and mine is not False:
            answered.append(case["heard"])
    requests = sum(case["mine"] for case in cases)
    times.sort()
    return {
        "맞음": f"{len(cases) - len(missed) - len(answered)}/{len(cases)}",
        "놓친 요청": f"{len(missed)}/{requests}",
        "잘못 답함": f"{len(answered)}/{len(cases) - requests}",
        "모름": unknown,
        "중앙(초)": round(times[len(times) // 2], 2),
        "최대(초)": round(times[-1], 2),
        "틀린 말": missed + answered,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    for name in args.models:
        model = LocalModel(name, args.base_url)
        await model.warm()
        for group in ("tuned", "held_out"):
            result = await measure(model, [case for case in cases if case["set"] == group])
            print(name, group, json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
