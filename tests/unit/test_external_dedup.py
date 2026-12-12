"""external 기능의 dedup: 원문을 이벤트로 쪼개는 키 추론과 이미 본 이벤트 거르기를 검증한다."""

import json
import pytest

from ash_industry.core.external import InMemorySeenStore, JsonlSeenStore, SeenStore, derive_events, ExternalEvent
from tests.fixtures.external_helpers import Clock, event


@pytest.mark.parametrize(
    ("source", "raw", "keys", "first_title"),
    [
        (
            "cal",
            json.dumps([{"id": "e1", "summary": "회의"}, {"id": "e2", "summary": "리뷰"}]),
            ["cal:e1", "cal:e2"],
            "회의",
        ),
        (
            "mail",
            json.dumps({"nextPageToken": "x", "messages": [{"messageId": "m1", "subject": "안녕"}]}),
            ["mail:m1"],
            "안녕",
        ),
        ("src", json.dumps({"uid": "only", "name": "단건"}), ["src:only"], "단건"),
    ],
    ids=["json_array", "wrapped_object_first_list_field", "object_without_list_is_single_item"],
)
def test_derive_events_infers_key_from_id_field(source: str, raw: str, keys: list[str], first_title: str) -> None:
    events = derive_events(source, raw)

    assert [e.key for e in events] == keys
    assert events[0].title == first_title


def test_derive_events_non_json_becomes_single_hashed_item() -> None:
    events = derive_events("src", "그냥 텍스트 응답")

    assert len(events) == 1
    assert events[0].key.startswith("src:")
    assert events[0].detail == "그냥 텍스트 응답"


MAIL_TEXT = """Found 2 messages matching 'label:경제 is:unread':

📧 MESSAGES:
  1. Message ID: 1a20bd0cc80c3cda
     Subject: 금리 동결 브리핑
     From: 뉴스레터 <news@example.com>
     Date: Mon, 23 Nov 2026 20:29:22 -0800
     Web Link: https://mail.google.com/mail/u/me/#all/1a20bd0cc80c3cda

  2. Message ID: 1a20bcf6a92c581c
     Subject: 환율 주간 정리
     Date: Mon, 23 Nov 2026 20:27:52 -0800

💡 USAGE:
  • Pass the Message IDs **as a list** to get_gmail_messages_content_batch()
"""

EVENT_TEXT = """Successfully retrieved 2 events from calendar 'primary' for me@example.com:
- "팀 회의" (Starts: 2026-12-18T17:30:00+09:00 [Asia/Seoul], Ends: 2026-12-18T18:30:00+09:00) ID: 6ks4d3k | Link: https://x/e
- "결혼식" (Starts: 2027-01-17 [weekday: Sunday], Ends: 2027-01-18 [exclusive all-day end]) ID: _6sq3acp

Next page token: Ek0KSxJJ
"""


def test_derive_events_splits_mail_text_into_one_event_per_message() -> None:
    events = derive_events("gmail", MAIL_TEXT)

    assert [e.key for e in events] == ["gmail:1a20bd0cc80c3cda", "gmail:1a20bcf6a92c581c"]
    assert [e.title for e in events] == ["금리 동결 브리핑", "환율 주간 정리"]
    assert events[0].occurred_at == "Mon, 23 Nov 2026 20:29:22 -0800" and "news@example.com" in events[0].detail
    assert "USAGE" not in events[1].detail
    added = "  2. Message ID: 1a20ffff00000000\n     Subject: 새 메일\n\n  3. Message ID"
    grown = MAIL_TEXT.replace("  2. Message ID", added)
    assert [e.key for e in derive_events("gmail", grown)][:2] == ["gmail:1a20bd0cc80c3cda", "gmail:1a20ffff00000000"]


def test_derive_events_splits_calendar_text_into_events() -> None:
    events = derive_events("cal", EVENT_TEXT)

    assert [(e.key, e.title, e.occurred_at) for e in events] == [
        ("cal:6ks4d3k", "팀 회의", "2026-12-18T17:30:00+09:00"), ("cal:_6sq3acp", "결혼식", "2027-01-17"),
    ]
    assert derive_events("gmail", "No messages found for query: 'label:경제'") == []


def test_derive_events_hash_key_is_stable_and_content_sensitive() -> None:
    a = derive_events("src", json.dumps([{"summary": "회의"}]))[0]
    b = derive_events("src", json.dumps([{"summary": "회의"}]))[0]

    c = derive_events("src", json.dumps([{"summary": "다른 회의"}]))[0]

    assert a.key == b.key
    assert a.key != c.key


def test_derive_events_truncates_detail_and_skips_empty_items() -> None:
    raw = json.dumps([{"id": "x", "body": "가" * 900}, ""])

    events = derive_events("src", raw, detail_max_chars=50)

    assert len(events) == 1
    assert len(events[0].detail) == 50


def test_derive_events_extracts_nested_datetime() -> None:
    raw = json.dumps([{"id": "e1", "start": {"dateTime": "2026-09-02T10:00:00"}}])

    assert derive_events("cal", raw)[0].occurred_at == "2026-09-02T10:00:00"


def test_derive_events_blank_raw_yields_nothing() -> None:
    assert derive_events("src", "   ") == []


async def _take(store: SeenStore, events: list[ExternalEvent], limit: int | None = None) -> list[ExternalEvent]:
    """폴러가 고르고 성찰이 전한 뒤 적는 흐름을 한 번에."""
    fresh = await store.unseen(events, limit)
    await store.mark(fresh)
    return fresh


@pytest.mark.asyncio
async def test_unseen_does_not_mark_until_mark_is_called() -> None:
    store = InMemorySeenStore()
    events = [event("s", "s:1")]

    assert len(await store.unseen(events)) == 1
    assert len(await store.unseen(events)) == 1
    await store.mark(events)
    assert await store.unseen(events) == []


@pytest.mark.asyncio
async def test_in_memory_seen_blocks_repoll() -> None:
    store = InMemorySeenStore()
    events = [event("s", "s:1"), event("s", "s:2")]

    first = await _take(store, events)

    assert isinstance(store, SeenStore)
    assert len(first) == 2
    assert await _take(store, events) == []


@pytest.mark.asyncio
async def test_in_memory_seen_expires_after_ttl() -> None:
    clock = Clock()
    store = InMemorySeenStore(ttl_sec=100.0, clock=clock)
    await _take(store, [event("s", "s:1")])

    clock.t += 101

    assert len(await _take(store, [event("s", "s:1")])) == 1


@pytest.mark.asyncio
async def test_in_memory_seen_truncates_to_max_keys() -> None:
    clock = Clock()
    store = InMemorySeenStore(max_keys=3, clock=clock)

    for i in range(5):
        clock.t += 1
        await _take(store, [event("s", f"s:{i}")])

    assert len(store) == 3


@pytest.mark.asyncio
async def test_jsonl_seen_survives_new_instance(tmp_path) -> None:
    path = str(tmp_path / "seen.jsonl")
    assert len(await _take(JsonlSeenStore(path=path), [event("s", "s:1"), event("s", "s:2")])) == 2

    second = JsonlSeenStore(path=path)

    assert await _take(second, [event("s", "s:1")]) == []
    assert len(await _take(second, [event("s", "s:3")])) == 1


@pytest.mark.asyncio
async def test_jsonl_seen_marks_only_events_within_limit(tmp_path) -> None:
    path = str(tmp_path / "seen.jsonl")
    events = [event("s", "s:1"), event("s", "s:1"), event("s", "s:2"), event("s", "s:3")]

    first = await _take(JsonlSeenStore(path=path), events, limit=2)
    reloaded = JsonlSeenStore(path=path)

    assert [e.key for e in first] == ["s:1", "s:2"]
    assert [e.key for e in await _take(reloaded, events)] == ["s:3"]


@pytest.mark.asyncio
async def test_jsonl_seen_prunes_expired_keys_on_load(tmp_path) -> None:
    path = str(tmp_path / "seen.jsonl")
    clock = Clock()
    await _take(JsonlSeenStore(path=path, clock=clock), [event("s", "s:1")])
    clock.t += 10_000

    reloaded = JsonlSeenStore(path=path, ttl_sec=100.0, clock=clock)

    assert len(await _take(reloaded, [event("s", "s:1")])) == 1


@pytest.mark.asyncio
async def test_jsonl_seen_ignores_corrupt_lines(tmp_path) -> None:
    path = tmp_path / "seen.jsonl"
    clock = Clock()
    path.write_text(f'{{"key": "s:1", "ts": {clock.t}}}\nnot json\n{{"no_key": 1}}\n', encoding="utf-8")

    store = JsonlSeenStore(path=str(path), clock=clock)

    assert await _take(store, [event("s", "s:1")]) == []
    assert len(store) == 1


async def test_seen_store_default_passes_everything_twice():
    store = SeenStore()
    events = [ExternalEvent(source="s", key="s:1")]

    assert await _take(store, events) == events
    assert await _take(store, events) == events  # 기억하지 않는다


def test_seen_store_implementations_inherit(tmp_path):
    assert isinstance(InMemorySeenStore(), SeenStore)
    assert isinstance(JsonlSeenStore(path=str(tmp_path / "seen.jsonl")), SeenStore)
