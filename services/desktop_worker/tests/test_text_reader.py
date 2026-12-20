"""[test] macOS 에서만: 빈 그림으로 미리 올리고, 그림이 아닌 자료는 거절한다."""

import sys
import pytest
from desktop_worker.text_reader import TextReader
from desktop_worker.screen_rules import ScreenRefused

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="Vision 은 macOS 에만 있다")


def test_refuses_bytes_that_are_not_an_image():
    with pytest.raises(ScreenRefused, match="그림"):
        TextReader().read(b"not an image")


def test_warm_up_runs_twice():
    reader = TextReader()
    reader.warm_up()
    reader.warm_up()
