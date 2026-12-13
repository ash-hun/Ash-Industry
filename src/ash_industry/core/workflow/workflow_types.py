"""[core] Workflow 화면이 받는 위임 간선과 백그라운드 작업 기록 값 타입."""

from typing import Any, Literal
from dataclasses import asdict, dataclass

DelegationKind = Literal["ask", "subagent", "orchestrate", "focus", "background"]
JobKind = Literal["schedule", "proactive", "consolidate", "external", "background"]


@dataclass(frozen=True)
class DelegationEdge:
    """source 에이전트가 target 에게 일을 맡긴 한 번. 끝나지 않았으면 ended_ms 와 ok 가 None 이다."""

    edge_id: str
    kind: DelegationKind
    source: str
    target: str
    label: str
    started_ms: int
    ended_ms: int | None = None
    ok: bool | None = None
    # 부른 쪽 세션. 지도는 보는 세션에서 나간 위임과 그 받는 쪽 세션(peer-<부른 쪽>-<받는 쪽>)의 위임만 그린다
    session_id: str = ""
    # 받는 쪽이 이 일에 쓴 토큰(입력, 캐시 읽기, 출력 합). 받는 쪽 세션이 따로 있는 ask 만 센다. 모르면 None
    tokens: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class JobRecord:
    """백그라운드 작업 하나의 마지막 실행. running 이면 지금 도는 중이다."""

    job_id: str
    kind: JobKind
    label: str
    runs: int
    running: bool
    last_started_ms: int | None = None
    last_ended_ms: int | None = None
    last_ok: bool | None = None
    last_error: str = ""
    fail_streak: int = 0  # 마지막 성공 뒤 연속 실패 수. 성공하면 0
    # 만든 결과를 건넸는가. 건넬 것이 없었으면(실행 실패, 알릴 것 없음) None. 실행은 됐는데 전달만 실패한 차례를 가른다
    delivered: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
