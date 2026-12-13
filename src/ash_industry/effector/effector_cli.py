"""[effector] 진입점. serve 는 셸과 파일 도구 일곱을 검증키와 함께 띄우고, keygen 은 키 한 쌍을 찍는다."""

import sys
import secrets
from pathlib import Path

from ash_industry.core.policy.capability import CapabilityVerifier, ReplayGuard, generate_keys
from ash_industry.effector.effector_config import EffectorServerConfig
from ash_industry.core.tools.tools_registry import ToolRegistry
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

USAGE = "usage: python -m ash_industry.effector [serve|keygen]"


def build_registry() -> ToolRegistry:
    """effector 가 맡는 도구. 백엔드의 같은 이름 도구가 이쪽으로 넘어온다(app/infra_builder)."""
    from ash_industry.core.tools.builtin.write_file import WriteFileTool
    from ash_industry.core.tools.builtin.edit_file import EditFileTool
    from ash_industry.core.tools.builtin.read_file import ReadFileTool
    from ash_industry.core.tools.builtin.list_dir import ListDirTool
    from ash_industry.core.tools.builtin.bash import BashTool
    from ash_industry.core.tools.builtin.glob import GlobTool
    from ash_industry.core.tools.builtin.grep import GrepTool

    registry = ToolRegistry()
    for tool in (BashTool(), ReadFileTool(), WriteFileTool(), EditFileTool(), GlobTool(), GrepTool(), ListDirTool()):
        registry.register(tool)
    return registry


def serve(cfg: EffectorServerConfig) -> None:
    import uvicorn

    from ash_industry.effector.effector_server import EffectorService, build_effector_app

    if not cfg.verify_key:
        raise SystemExit("ASH_EFFECTOR__VERIFY_KEY 가 없다. `python -m ash_industry.effector keygen` 으로 만든다")
    replay = ReplayGuard(path=Path(cfg.state_dir).expanduser() / "replay.jsonl") if cfg.state_dir else None
    service = EffectorService(build_registry(), CapabilityVerifier(cfg.verify_key, replay=replay))
    logger.info(f"[Effector] serving {len(service.specs())} tools on {cfg.host}:{cfg.port}")
    uvicorn.run(build_effector_app(service, cfg.access_key), host=cfg.host, port=cfg.port, log_level="warning")


def main(argv: list[str]) -> None:
    command = argv[0] if argv else "serve"
    if command == "keygen":
        signing, verify = generate_keys()
        print(f"ASH_EFFECTOR__SIGNING_KEY={signing}")
        print(f"ASH_EFFECTOR__VERIFY_KEY={verify}")
        print(f"ASH_EFFECTOR__ACCESS_KEY={secrets.token_hex(24)}")
        return
    if command == "serve":
        serve(EffectorServerConfig())
        return
    print(USAGE, file=sys.stderr)
    raise SystemExit(2)
