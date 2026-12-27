"""voice: OverhearStore 가 하려던 말과 표시를 본인만 읽는 파일에 남기는지 본다."""

from ash_industry.voice.overhear_store import KEEP, OverhearStore, Suggestion


def item(number: int, at_ms: int = 0) -> Suggestion:
    return Suggestion(id=str(number), at_ms=at_ms, key=f"loop:{number}", fact="할 일", line="말")


def test_marks_survive_a_restart_and_marking_twice_is_the_same(tmp_path):
    path = tmp_path / "overhear.json"
    store = OverhearStore(str(path))
    store.add(item(1))
    store.add(item(2))
    for _ in range(2):
        assert store.mark("1", "right")
    store.mark("2", "wrong")
    store.mark("2", None)

    again = OverhearStore(str(path))

    assert [x.id for x in again.recent(5)] == ["2", "1"]
    assert again.counts() == {"right": 1, "wrong": 0}
    assert path.stat().st_mode & 0o777 == 0o600


def test_unknown_id_and_broken_file(tmp_path):
    path = tmp_path / "overhear.json"
    path.write_text("{", encoding="utf-8")
    store = OverhearStore(str(path))

    assert store.recent(5) == []
    assert not store.mark("x", "right")


def test_said_since_and_old_items_are_dropped(tmp_path):
    store = OverhearStore(str(tmp_path / "overhear.json"))
    for number in range(KEEP + 1):
        store.add(item(number, at_ms=number))

    assert len(store.recent(KEEP * 2)) == KEEP
    assert store.said_since(KEEP) == {f"loop:{KEEP}"}
