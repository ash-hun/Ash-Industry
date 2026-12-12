"""session 의 SessionRepo 기본 클래스: 저장 동작이 없고, 두 저장소가 이를 물려받고, 턴 되모으기가 맞는지 검증한다."""

import pytest

from ash_industry.agent_layer.session.session_protocol import SessionEntry, SessionRepo, order_by_turn
from ash_industry.agent_layer.session.postgres import PostgresSessionRepo
from ash_industry.agent_layer.session.jsonl import JsonlSessionRepo


def _entry(name: str, turn_id: str | None = None) -> SessionEntry:
    return SessionEntry(id=name, timestamp=0, type="message", content={"text": name}, turn_id=turn_id)


def _names(entries: list[SessionEntry]) -> list[str]:
    return [e.id for e in entries]


def test_order_by_turn_keeps_contiguous_turns_and_untagged_entries_in_place():
    entries = [
        _entry("u1"), _entry("a1", "t1"), _entry("r1", "t1"), _entry("a2", "t1"), _entry("u2"), _entry("a3", "t2"),
    ]

    assert _names(order_by_turn(entries)) == ["u1", "a1", "r1", "a2", "u2", "a3"]


def test_order_by_turn_gathers_a_detached_turn_at_its_last_entry():
    """뒤로 넘긴 턴(t1)의 결과가 다음 턴(t2) 뒤에 저장돼도 t1 이 통째로 t2 뒤에 온다."""
    entries = [
        _entry("u1"), _entry("a1", "t1"), _entry("ack"), _entry("u2"), _entry("a2", "t2"), _entry("r1", "t1"),
        _entry("a1b", "t1"),
    ]

    assert _names(order_by_turn(entries)) == ["u1", "ack", "u2", "a2", "a1", "r1", "a1b"]


def test_order_by_turn_of_empty_is_empty():
    assert order_by_turn([]) == []

DSN = "postgresql://unused@localhost/none"  # 연결하지 않는다


def test_session_repos_share_base(tmp_path):
    assert isinstance(JsonlSessionRepo(sessions_root=str(tmp_path)), SessionRepo)
    assert isinstance(PostgresSessionRepo(DSN), SessionRepo)


async def test_session_repo_base_has_no_storage():
    repo = SessionRepo()

    with pytest.raises(NotImplementedError):
        await repo.get_messages("s")
    with pytest.raises(NotImplementedError):
        await repo.create("s")
