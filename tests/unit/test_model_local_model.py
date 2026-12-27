"""[tests] YES, NO, 그 밖의 답과 연결 실패를 참, 거짓, 모름으로 바꾸는지."""

import json
import httpx
import pytest

from ash_industry.model_layer.local_model import LocalModel


def model(reply):
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(200, json={"message": {"content": reply}})

    return LocalModel("m", "http://local/", httpx.MockTransport(handle)), sent


@pytest.mark.parametrize(
    ("reply", "expected"),
    [("YES", True), (" no.", False), ("글쎄요", None), ("", None), (httpx.ConnectError("x"), None)],
)
async def test_ask_reads_one_word(reply, expected):
    yes_no, _ = model(reply)

    assert await yes_no.ask("규칙", {"heard": "안녕"}) is expected


async def test_ask_and_warm_keep_the_model_loaded_without_thinking():
    yes_no, sent = model("YES")
    await yes_no.ask("규칙", {"heard": "안녕"})
    await yes_no.warm()

    assert all(body["keep_alive"] == "30m" and body["think"] is False for body in sent)
    assert sent[1]["messages"] == []


async def test_write_returns_the_text_with_the_asked_length():
    bodies = []

    def answer(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "내일입니다."}})

    model = LocalModel("m", "http://local", httpx.MockTransport(answer))

    assert await model.write("rules", "text", 80, 5.0) == "내일입니다."
    assert bodies[0]["options"]["num_predict"] == 80
    assert bodies[0]["messages"][1]["content"] == "text"
