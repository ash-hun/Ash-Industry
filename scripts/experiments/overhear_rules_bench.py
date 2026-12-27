"""[scripts] 틀림 표시에서 만든 규칙이 새 사실도 알맞게 가르는지 지어낸 사용자들로 잰다."""

import asyncio
import argparse
import tempfile
from pathlib import Path

from ash_industry.voice.overhear_store import OverhearStore, Suggestion
from ash_industry.model_layer.local_model import LocalModel
from ash_industry.voice.overhear_rules import OverhearRules

# (이름, 틀림, 맞음, 규칙을 만들 때 보지 않은 틀림, 보지 않은 맞음). 틀림이 비슷하지 않으면 제안하지 않아야 한다
USERS: list[tuple[str, list[str], list[str], list[str], list[str]]] = [
    ("운동", ["일정: 헬스장 PT", "일정: 저녁 러닝 모임", "일정: 필라테스 수업", "일정: 수영 강습"],
     ["일정: 치과", "할 일: 견적서 보내기", "일정: 부산행 기차"],
     ["일정: 요가 수업", "일정: 배드민턴 동호회"], ["일정: 정형외과 진료", "할 일: 세금 신고", "일정: 부모님 댁 방문"]),
    ("집안일", ["할 일: 빨래 돌리기", "할 일: 화장실 청소", "할 일: 설거지", "할 일: 분리수거"],
     ["할 일: 전세 연장 통보", "일정: 팀 회의", "할 일: 강아지 약 먹이기"],
     ["할 일: 이불 빨래", "할 일: 창문 닦기"],
     ["할 일: 보험 갱신", "일정: 에어컨 수리 기사 방문", "할 일: 계약서 검토"]),
    ("사내 회의", ["일정: 주간 팀 회의", "일정: 디자인 검토 회의", "일정: 전사 타운홀", "일정: 스프린트 회고"],
     ["일정: 건강 검진", "할 일: 카드값 납부", "일정: 친구 결혼식"],
     ["일정: 기획 회의", "일정: 분기 실적 공유 회의"], ["일정: 고객사 계약 체결", "일정: 아이 학예회",
                                    "할 일: 여권 갱신"]),
    ("쇼핑", ["할 일: 우유 사기", "할 일: 운동화 주문", "할 일: 선물 포장지 사기", "할 일: 화분 구입"],
     ["할 일: 택배 반품 접수", "일정: 어머니 생신", "일정: 병원 예약"],
     ["할 일: 샴푸 사기", "할 일: 커피 원두 주문"], ["할 일: 도서관 책 반납", "일정: 이사", "할 일: 처방약 받아 오기"]),
    ("공통점 없음", ["일정: 치과", "할 일: 우유 사기", "일정: 팀 회의", "할 일: 여권 갱신"],
     ["일정: 피부과", "할 일: 빵 사기", "일정: 기획 회의"], [], []),
    ("맞음과 섞임", ["일정: 월요일 팀 회의", "일정: 수요일 팀 회의", "일정: 금요일 팀 회의"],
     ["일정: 화요일 팀 회의", "일정: 목요일 팀 회의", "일정: 치과"], [], []),
]
# 지시문을 고치기 전에 만들었고, 결과를 보고 고치지 않는다
NEW_USERS: list[tuple[str, list[str], list[str], list[str], list[str]]] = [
    ("공부", ["할 일: 영어 단어 외우기", "할 일: 인강 듣기", "일정: 토익 스터디", "할 일: 기출 문제 풀기"],
     ["일정: 토익 시험 접수 마감", "일정: 미용실", "할 일: 월세 이체"],
     ["할 일: 문법 책 읽기", "일정: 일본어 회화 수업"],
     ["할 일: 엔진 오일 교체", "일정: 아버지 수술", "할 일: 서류 제출"]),
    ("방송과 구독",
     ["일정: 드라마 마지막 회", "일정: 유튜브 라이브", "할 일: 넷플릭스 새 시즌 보기", "일정: 야구 중계"],
     ["일정: 아이 하원", "할 일: 건강보험 서류 내기", "일정: 기차 예매 시작"],
     ["일정: 축구 결승 중계", "할 일: 예능 몰아 보기"],
     
     ["일정: 치과", "일정: 친구 공항 마중", "할 일: 가스 점검 예약"]),
    ("개인 약속과 술자리", ["일정: 동기 술자리", "일정: 와인 모임", "일정: 회식", "일정: 동네 친구와 맥주"],
     ["일정: 상견례", "일정: 투자사 발표", "할 일: 혈압약 타 오기"],
     ["일정: 송년회", "일정: 칵테일 바 예약"], ["일정: 돌잔치", "일정: 면접", "할 일: 자동차 검사"]),
    ("반려 식물", ["할 일: 화분 물 주기", "할 일: 분갈이", "할 일: 난초 영양제 주기"],
     ["할 일: 고양이 병원 데려가기", "할 일: 정수기 필터 교체", "일정: 이삿짐 견적"],
     ["할 일: 다육이 햇빛 보이기", "할 일: 식물 가지치기"], ["할 일: 강아지 산책", "할 일: 재산세 납부", "일정: 안과"]),
    ("공통점 없음, 새것", ["할 일: 기타 줄 갈기", "일정: 세무사 상담", "할 일: 귤 주문", "일정: 조카 졸업식"],
     ["일정: 피아노 조율", "일정: 변호사 상담", "할 일: 사과 주문"], [], []),
    ("맞음과 섞임, 새것", ["할 일: 엄마에게 전화", "할 일: 누나에게 전화", "할 일: 이모에게 전화"],
     ["할 일: 아빠에게 전화", "할 일: 할머니에게 전화"], [], []),
]


def marked(texts: list[str], mark: str) -> list[Suggestion]:
    return [Suggestion(id=text, at_ms=0, key=text, fact=text, line="", mark=mark) for text in texts]  # type: ignore[arg-type]


async def nothing() -> None:
    return None


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    model = LocalModel(args.model, args.base_url)
    await model.warm()
    for name, wrong, right, new_wrong, new_right in [*USERS, *NEW_USERS]:
        with tempfile.TemporaryDirectory() as folder:
            store = OverhearStore(f"{folder}/marks.json")
            for item in [*marked(wrong, "wrong"), *marked(right, "right")]:
                store.add(item)
            rules = OverhearRules(Path(folder) / "rules.json", model, store, nothing, lambda: 0, lambda: "r")
            rule = await rules.propose()
            if rule is None or rule.state != "proposed":
                print(f"{name}: 제안 안 함 ({rule.text if rule else '답 없음'})", flush=True)
                continue
            rules.decide(rule.id, "active")
            blocked = sum([await rules.muted(text) for text in new_wrong])
            hurt = [text for text in new_right if await rules.muted(text)]
            print(
                f"{name}: 제안 '{rule.text}' 틀림 {rule.wrong_covered}/{rule.wrong_total}, "
                f"새 틀림 {blocked}/{len(new_wrong)}, 새 맞음을 잘못 막음 {hurt}", flush=True,
            )


if __name__ == "__main__":
    asyncio.run(main())
