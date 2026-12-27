"""voice: 멈추라는 말과 이름을 가르고, 조용히 상태가 재시작 뒤에도 이어지는지 본다."""

import pytest

from ash_industry.voice.hush import HushState, is_hush, says_name, split_names

NAMES = ("자비스", "jarvis")


@pytest.mark.parametrize("text", [
    "조용히 해", "조용히해.", "아니야 아니야 아무 일도 없었어 조용히 해", "All shut up", "자비스, 그만!",
    "이제 좀 그만해줘", "Jarvis, stop.", "나한테 말 걸지 마", "please be quiet", "멈춰", "조용히 좀 해주세요",
])
def test_is_hush_hears_a_request_to_stop(text):
    assert is_hush(text, NAMES)


@pytest.mark.parametrize("text", [
    "", "음악 그만 틀어", "회의 때는 조용히 해야 해", "엄마한테 말하지 마", "자비스",
    "조용히 해 그리고 내일 일정 알려줘", "조용히 하지 마", "stop the timer", "밖이 너무 시끄러워",
    "어제 도서관에서 떠드는 사람들이 있어서 사서가 와서 여러 번 주의를 주다가 결국 모두에게 큰 소리로 조용히 해",
])
def test_is_hush_leaves_other_speech_alone(text):
    assert not is_hush(text, NAMES)


def test_is_hush_leaves_short_words_when_they_mean_something_else():
    assert not is_hush("그만", NAMES, alone=False)
    assert is_hush("조용히 해", NAMES, alone=False)


def test_says_name_ignores_spacing_and_case():
    names = split_names("자비스, Jarvis ,")

    assert names == NAMES
    assert says_name("야 자비스 조용히 해", names)
    assert says_name("JARVIS!", names)
    assert not says_name("서비스 배포는 내일", names)


def test_hush_state_survives_a_restart_and_repeats_safely(tmp_path):
    path = str(tmp_path / "deep" / "hush.json")
    state = HushState(path)

    assert not state.on
    assert state.set(True)
    assert not state.set(True)
    assert HushState(path).on
    assert HushState(path).set(False)
    assert not HushState(path).on


def test_hush_state_with_a_broken_file_starts_awake(tmp_path):
    path = tmp_path / "hush.json"
    path.write_text("[", encoding="utf-8")

    assert not HushState(str(path)).on
