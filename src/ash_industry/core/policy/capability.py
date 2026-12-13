"""[core] 승인된 도구 호출을 인자 지문에 묶는 capability token. 백엔드가 서명키로 만들고 실행하는 쪽이 검증키로 검사."""

import json
import time
import base64
import hashlib
from typing import Any
from pathlib import Path
from pydantic import BaseModel
from collections.abc import Callable, Mapping
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ash_industry.core.policy.run_rules import NOTIFY_EXCLUDED, NOTIFY_REFUSAL, RunKind

DEFAULT_TTL_SEC = 300
KEY_BYTES = 32


class CapabilityError(Exception):
    """token 이 이 호출을 허락하지 않는다. reason 은 사람이 읽는 한 줄이고 인자 값은 담지 않는다."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class CapabilityToken(BaseModel, frozen=True):
    """승인된 호출 하나. 같은 call_id 는 한 번만 쓰인다."""

    tool: str
    digest: str
    call_id: str
    agent: str
    exp: int
    # 발급한 run 의 종류. notify 로는 쓰기 도구(NOTIFY_EXCLUDED)를 돌릴 수 없다. 옛 token 은 act 로 읽힌다
    run_kind: RunKind = "act"


def canonical_digest(params: Mapping[str, Any]) -> str:
    """인자의 지문. 키 순서와 공백에 무관하고 값은 남기지 않는다. 순수 함수."""
    canonical = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def generate_keys() -> tuple[str, str]:
    """(서명키, 검증키). 서명키는 백엔드 .env 에, 검증키는 effector 에만 준다."""
    private = Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization

    raw = private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    return _b64(raw), verify_key_of(_b64(raw))


def verify_key_of(signing_key: str) -> str:
    from cryptography.hazmat.primitives import serialization

    public = _load_private(signing_key).public_key()
    return _b64(public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def _load_private(text: str) -> Ed25519PrivateKey:
    raw = _unb64(text.strip())
    if len(raw) != KEY_BYTES:
        raise ValueError("서명키는 base64url 로 적은 32바이트다")
    return Ed25519PrivateKey.from_private_bytes(raw)


def _load_public(text: str) -> Ed25519PublicKey:
    raw = _unb64(text.strip())
    if len(raw) != KEY_BYTES:
        raise ValueError("검증키는 base64url 로 적은 32바이트다")
    return Ed25519PublicKey.from_public_bytes(raw)


class ReplayGuard:
    """call_id 를 만료까지 기억해 같은 token 의 두 번째 실행을 막는다. 만료된 것은 다음 claim 때 비운다.

    path 를 주면 쓴 id 를 jsonl 로 적어 두고 다시 뜰 때 살아 있는 것만 읽는다. 재시작이 ttl 안의 token 을 되살리지 않게.
    """

    def __init__(self, clock: Callable[[], float] = time.time, path: Path | None = None) -> None:
        self._clock = clock
        self._path = path
        self._used: dict[str, int] = {}
        if path is not None:
            self._load()

    def _load(self) -> None:
        assert self._path is not None
        now = self._clock()
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("exp", 0) > now and isinstance(entry.get("id"), str):
                self._used[entry["id"]] = int(entry["exp"])
        # 살아 있는 것만 다시 쓴다. 파일이 만료된 줄로 끝없이 자라지 않게
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            "".join(json.dumps({"id": k, "exp": v}) + "\n" for k, v in self._used.items()), encoding="utf-8",
        )

    def claim(self, call_id: str, exp: int) -> bool:
        now = self._clock()
        self._used = {k: v for k, v in self._used.items() if v > now}
        if call_id in self._used:
            return False
        self._used[call_id] = exp
        if self._path is not None:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"id": call_id, "exp": exp}) + "\n")
        return True


class CapabilityIssuer:
    """승인 직후의 (도구, 인자) 에 서명한다. 발급한 token 은 ttl 안에 한 번만 쓰인다."""

    def __init__(
        self, signing_key: str, ttl_sec: int = DEFAULT_TTL_SEC, clock: Callable[[], float] = time.time,
    ) -> None:
        self._key = _load_private(signing_key)
        self._ttl = ttl_sec
        self._clock = clock
        self.verify_key = verify_key_of(signing_key)

    def issue(
        self, tool: str, params: Mapping[str, Any], call_id: str, agent: str, run_kind: RunKind = "act",
    ) -> str:
        token = CapabilityToken(
            tool=tool, digest=canonical_digest(params), call_id=call_id, agent=agent,
            exp=int(self._clock()) + self._ttl, run_kind=run_kind,
        )
        body = token.model_dump_json().encode("utf-8")
        return f"{_b64(body)}.{_b64(self._key.sign(body))}"


class CapabilityVerifier:
    """받은 인자로 지문을 다시 만들어 token 과 맞춘다. 서명, 도구 이름, 지문, 만료, 재사용 중 하나라도 어긋나면 거부."""

    def __init__(
        self, verify_key: str, clock: Callable[[], float] = time.time, replay: ReplayGuard | None = None,
    ) -> None:
        self._key = _load_public(verify_key)
        self._clock = clock
        self._replay = replay if replay is not None else ReplayGuard(clock)

    def verify(self, blob: str | None, tool: str, params: Mapping[str, Any]) -> CapabilityToken:
        if not blob:
            raise CapabilityError("capability 없음")
        body_text, _, sig_text = blob.partition(".")
        try:
            body = _unb64(body_text)
            self._key.verify(_unb64(sig_text), body)
            token = CapabilityToken.model_validate_json(body)
        except (InvalidSignature, ValueError):
            raise CapabilityError("capability 서명이 맞지 않음") from None
        if token.tool != tool:
            raise CapabilityError(f"capability 는 '{token.tool}' 용인데 '{tool}' 을 부름")
        if token.digest != canonical_digest(params):
            raise CapabilityError("승인한 인자와 다름")
        if token.run_kind != "act" and tool in NOTIFY_EXCLUDED:
            raise CapabilityError(NOTIFY_REFUSAL)
        if token.exp <= self._clock():
            raise CapabilityError("capability 만료")
        if not self._replay.claim(token.call_id, token.exp):
            raise CapabilityError("이미 쓴 capability")
        return token
