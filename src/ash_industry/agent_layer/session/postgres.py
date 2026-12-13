"""[agent_layer] 세션 메타와 메시지를 PostgreSQL 테이블에 영속한다(asyncpg 풀)."""

import json
import asyncio
import builtins
from typing import Any
from collections.abc import Collection

from ash_industry.agent_layer.session.session_protocol import (
    PROACTIVE_ENTRY,
    SessionEntry,
    SessionMetadata,
    SessionRepo,
    deserialize_message,
    order_by_turn,
)
from ash_industry.model_layer.model_types import Message
from ash_industry.memory.scope import MAIN_AGENT


class PostgresSessionRepo(SessionRepo):
    """
    PostgreSQL 기반 세션 영속성.
    asyncpg 커넥션 풀을 사용하며 이벤트 루프가 바뀌면 풀을 자동 재생성한다.

    테이블 스키마는 _ensure_tables()에서 자동 생성(CREATE IF NOT EXISTS).

    환경변수: ASH_SESSION__POSTGRES_DSN=postgresql://user:pw@host:5432/db
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        # asyncpg 는 타입 스텁이 없어 풀을 Any 로 다룬다
        self._pool: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def _get_pool(self) -> Any:
        import asyncpg as _asyncpg

        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        if self._pool is None or self._loop is not current_loop:
            self._pool = await _asyncpg.create_pool(self._dsn)
            self._loop = current_loop
            await self._ensure_tables()

        return self._pool

    async def _ensure_tables(self) -> None:
        pool = self._pool
        assert pool
        async with pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS ash_sessions (
                    session_id    TEXT    PRIMARY KEY,
                    cwd           TEXT    NOT NULL,
                    parent_id     TEXT,
                    created_at    BIGINT  NOT NULL,
                    updated_at    BIGINT  NOT NULL,
                    message_count INTEGER NOT NULL DEFAULT 0
                )
            """)
            # 기존 테이블에 parent_id 컬럼이 없으면 추가 (하위 호환)
            await conn.execute("""
                ALTER TABLE ash_sessions ADD COLUMN IF NOT EXISTS parent_id TEXT
            """)
            # 최상위 에이전트 도입 전 세션은 전부 main 이다
            await conn.execute(f"""
                ALTER TABLE ash_sessions ADD COLUMN IF NOT EXISTS agent_id TEXT NOT NULL DEFAULT '{MAIN_AGENT}'
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS ash_entries (
                    id          TEXT    PRIMARY KEY,
                    session_id  TEXT    NOT NULL REFERENCES ash_sessions(session_id) ON DELETE CASCADE,
                    parent_id   TEXT,
                    timestamp   BIGINT  NOT NULL,
                    type        TEXT    NOT NULL,
                    content     JSONB   NOT NULL
                )
            """)
            # 한 턴의 메시지는 같은 ms 에 여럿 저장된다. 시각만으로 정렬하면 tool_result 가
            # 다음 assistant 뒤로 섞여 provider 가 거부한다. 삽입 순번으로 순서를 고정한다
            await conn.execute("""
                ALTER TABLE ash_entries ADD COLUMN IF NOT EXISTS seq BIGSERIAL
            """)
            # 루프가 만든 메시지가 속한 턴. 뒤로 넘긴 턴의 항목이 다음 턴과 섞여 저장돼도 읽을 때 되모은다
            await conn.execute("""
                ALTER TABLE ash_entries ADD COLUMN IF NOT EXISTS turn_id TEXT
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_ash_entries_session_id
                ON ash_entries(session_id, timestamp)
            """)

    async def create(
        self, session_id: str | None = None, cwd: str = ".", agent_id: str = MAIN_AGENT
    ) -> SessionMetadata:
        pool = await self._get_pool()
        sid = session_id or self._new_id()
        now = self._now_ms()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO ash_sessions
                    (session_id, cwd, parent_id, created_at, updated_at, message_count, agent_id)
                VALUES ($1, $2, NULL, $3, $4, 0, $5)
                ON CONFLICT (session_id) DO NOTHING
                """,
                sid, cwd, now, now, agent_id,
            )
            row = await conn.fetchrow("SELECT * FROM ash_sessions WHERE session_id = $1", sid)
        return SessionMetadata(**dict(row))

    async def get_meta(self, session_id: str) -> SessionMetadata | None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM ash_sessions WHERE session_id = $1", session_id)
        return SessionMetadata(**dict(row)) if row is not None else None

    async def list(self, cwd: str = "") -> builtins.list[SessionMetadata]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            if cwd:
                rows = await conn.fetch(
                    "SELECT * FROM ash_sessions WHERE cwd = $1 ORDER BY updated_at DESC", cwd
                )
            else:
                rows = await conn.fetch(
                    "SELECT * FROM ash_sessions ORDER BY updated_at DESC"
                )
        return [SessionMetadata(**dict(row)) for row in rows]

    async def create_branch(self, parent_session_id: str) -> SessionMetadata:
        pool = await self._get_pool()
        branch_id = self._new_id()
        now = self._now_ms()
        async with pool.acquire() as conn:
            parent_row = await conn.fetchrow(
                "SELECT * FROM ash_sessions WHERE session_id = $1", parent_session_id
            )
            if not parent_row:
                raise ValueError(f"Parent session {parent_session_id!r} not found")
            parent_cwd: str = parent_row["cwd"]
            parent_count: int = parent_row["message_count"]
            parent_agent: str = parent_row["agent_id"]

            await conn.execute(
                """
                INSERT INTO ash_sessions
                    (session_id, cwd, parent_id, created_at, updated_at, message_count, agent_id)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                branch_id, parent_cwd, parent_session_id, now, now, parent_count, parent_agent,
            )
            # 부모 메시지를 브랜치에 복사
            await conn.execute(
                """
                INSERT INTO ash_entries (id, session_id, parent_id, timestamp, type, content, turn_id)
                SELECT gen_random_uuid()::text, $1, parent_id, timestamp, type, content, turn_id
                FROM ash_entries
                WHERE session_id = $2 AND type = 'message'
                ORDER BY timestamp, seq
                """,
                branch_id, parent_session_id,
            )
        return SessionMetadata(
            session_id=branch_id,
            cwd=parent_cwd,
            created_at=now,
            updated_at=now,
            message_count=parent_count,
            parent_id=parent_session_id,
            agent_id=parent_agent,
        )

    async def get_messages(self, session_id: str, skip_turns: Collection[str] = ()) -> builtins.list[Message]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, timestamp, content, turn_id FROM ash_entries
                WHERE session_id = $1 AND type = 'message'
                ORDER BY timestamp, seq
                """,
                session_id,
            )
        entries = [
            SessionEntry(
                id=row["id"], timestamp=row["timestamp"], type="message", content=_content(row), turn_id=row["turn_id"],
            )
            for row in rows if row["turn_id"] not in skip_turns
        ]
        messages: builtins.list[Message] = []
        for entry in order_by_turn(entries):
            msg = deserialize_message(entry.content)
            if msg:
                messages.append(msg)
        return messages

    async def append(self, session_id: str, message: Message, turn_id: str | None = None) -> str:
        pool = await self._get_pool()
        entry_id = self._new_id()
        now = self._now_ms()
        content = self._message_content(message)
        # 항목과 세션의 수를 한 트랜잭션에. 둘 사이에서 죽으면 message_count 가 항목 수와 어긋난 채 남는다
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute(
                """
                INSERT INTO ash_entries (id, session_id, parent_id, timestamp, type, content, turn_id)
                VALUES ($1, $2, NULL, $3, 'message', $4::jsonb, $5)
                """,
                entry_id, session_id, now, json.dumps(content), turn_id,
            )
            await conn.execute(
                """
                UPDATE ash_sessions
                SET updated_at = $1, message_count = message_count + 1
                WHERE session_id = $2
                """,
                now, session_id,
            )
        return entry_id

    async def append_proactive(
        self, session_id: str, message_id: str, text: str, entry_type: str = PROACTIVE_ENTRY
    ) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO ash_entries (id, session_id, parent_id, timestamp, type, content)
                VALUES ($1, $2, NULL, $3, $4, $5::jsonb)
                ON CONFLICT (id) DO NOTHING
                """,
                message_id, session_id, self._now_ms(), entry_type, json.dumps({"text": text}),
            )

    async def get_proactive(
        self, session_id: str, entry_type: str = PROACTIVE_ENTRY
    ) -> builtins.list[SessionEntry]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, timestamp, type, content FROM ash_entries
                WHERE session_id = $1 AND type = $2
                ORDER BY timestamp, seq
                """,
                session_id, entry_type,
            )
        return [
            SessionEntry(id=row["id"], timestamp=row["timestamp"], type=row["type"], content=_content(row))
            for row in rows
        ]

    async def delete(self, session_id: str) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM ash_sessions WHERE session_id = $1", session_id
            )

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None
            self._loop = None


def _content(row: Any) -> dict[str, Any]:
    """asyncpg 는 JSONB 를 버전과 설정에 따라 str 또는 dict 로 돌려준다."""
    raw = row["content"]
    content: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
    return content
