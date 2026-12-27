"""[scripts] 곁에서 들은 대화에서 말할 때와 침묵할 때를 가리는 모델을 지어낸 사례로 잰다."""

import json
import time
import asyncio
import argparse
from typing import Any
from pathlib import Path

from ash_industry.voice.overhear_judge import Fact, OverhearJudge
from ash_industry.model_layer.local_model import LocalModel

CASES = Path(__file__).with_name("overhear_cases.json")


async def measure(judge: OverhearJudge, cases: list[dict[str, Any]]) -> dict[str, object]:
    missed: list[str] = []
    wrong_line: list[str] = []
    interrupted: list[str] = []
    times: list[float] = []
    for case in cases:
        started = time.perf_counter()
        remark = await judge.decide([Fact(text, text) for text in case["facts"]], case["talk"])
        times.append(time.perf_counter() - started)
        if case["speak"] and remark is None:
            missed.append(case["key"])
        elif case["speak"] and remark is not None and case["key"] not in remark.line:
            wrong_line.append(remark.line)
        elif not case["speak"] and remark is not None:
            interrupted.append(remark.line)
    needed = sum(case["speak"] for case in cases)
    times.sort()
    return {
        "말할 때 말함": f"{needed - len(missed)}/{needed}",
        "침묵할 때 말함": f"{len(interrupted)}/{len(cases) - needed}",
        "중앙(초)": round(times[len(times) // 2], 2),
        "최대(초)": round(times[-1], 2),
        "놓침": missed,
        "잘못": interrupted,
        "내용 틀림": wrong_line,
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
        for group in dict.fromkeys(case["set"] for case in cases):
            result = await measure(OverhearJudge(model), [case for case in cases if case["set"] == group])
            print(name, group, json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
