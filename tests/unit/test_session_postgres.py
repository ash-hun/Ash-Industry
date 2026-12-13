"""session 의 Postgres 저장소: append 가 항목 삽입과 세션 수 갱신을 한 트랜잭션으로 묶는다."""

import re
from typing import Any

from ash_industry.agent_layer.session.postgres import PostgresSessionRepo
from ash_industry.model_layer.model_types import UserMessage
from tests.fixtures.fake_asyncpg import install_fake_asyncpg

DSN = "postgresql://unused@localhost/none"


async def test_append_writes_the_entry_and_the_count_inside_one_transaction(monkeypatch):
    seen: list[str] = []

    def handler(sql: str, args: tuple[Any, ...]) -> Any:
        table = re.search(r"(?:INTO|UPDATE)\s+(\w+)", sql)
        seen.append(sql.split(" ")[0] + (f" {table.group(1)}" if table else ""))
        return "OK"

    install_fake_asyncpg(monkeypatch, handler)
    repo = PostgresSessionRepo(DSN)

    await repo.append("s1", UserMessage(content="hi"), "t1")

    tail = seen[seen.index("BEGIN"):]
    assert tail == ["BEGIN", "INSERT ash_entries", "UPDATE ash_sessions", "COMMIT"]
