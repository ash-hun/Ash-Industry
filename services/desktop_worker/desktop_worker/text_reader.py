"""[desktop_worker] 창 그림의 글자와 자리를 macOS 글자 인식(Vision)으로 이 Mac 안에서 읽는다."""

from typing import Any
from desktop_worker.screen_rules import ScreenRefused, TextBox

LANGUAGES = ["ko-KR", "en-US"]
WARM_UP_SIDE = 256


class TextReader:
    """Vision 은 macOS 에만 있어 부를 때 불러온다. 그래서 CI(리눅스)도 이 모듈을 import 할 수 있다."""

    def read(self, image: bytes) -> list[TextBox]:
        import objc
        import Quartz
        # 작업 스레드에는 autorelease pool 이 없다. 그림을 여는 것까지 안에 두지 않으면 부를 때마다 약 19MB 가 남는다
        with objc.autorelease_pool():
            source = Quartz.CGImageSourceCreateWithData(image, None)
            picture = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None) if source else None
            if picture is None:
                raise ScreenRefused("창 그림을 열지 못했다")
            return _recognize(picture)

    def warm_up(self) -> None:
        """첫 인식은 모델을 올리느라 길게는 15초쯤 걸린다. 빈 그림으로 미리 올린다."""
        import objc
        import Quartz
        with objc.autorelease_pool():
            canvas = Quartz.CGBitmapContextCreate(
                None, WARM_UP_SIDE, WARM_UP_SIDE, 8, 0, Quartz.CGColorSpaceCreateDeviceRGB(),
                Quartz.kCGImageAlphaPremultipliedLast,
            )
            _recognize(Quartz.CGBitmapContextCreateImage(canvas))


def _recognize(picture: Any) -> list[TextBox]:
    import Vision
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(LANGUAGES)
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(picture, None)
    done, error = handler.performRequests_error_([request], None)
    if not done:
        raise ScreenRefused(f"macOS 글자 인식이 실패했다(코드 {error.code() if error else '없음'})")
    return [_to_box(found) for found in request.results() or []]


def _to_box(found: Any) -> TextBox:
    # Vision 의 좌표는 0~1 이고 원점이 왼쪽 아래다
    box = found.boundingBox()
    return TextBox(
        text=str(found.topCandidates_(1)[0].string()), x=box.origin.x, y=1 - box.origin.y - box.size.height,
        width=box.size.width, height=box.size.height,
    )
