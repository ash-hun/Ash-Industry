"""[effector] effector 프로세스의 설정. 검증키 하나가 전부이고 백엔드의 비밀값은 받지 않는다."""

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_PORT = 7790


class EffectorServerConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASH_EFFECTOR__", extra="ignore")

    # 백엔드 서명키의 짝. `python -m ash_industry.effector keygen` 이 둘을 함께 만든다
    verify_key: str = ""
    host: str = "0.0.0.0"
    port: int = DEFAULT_PORT
