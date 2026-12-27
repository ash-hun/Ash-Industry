# Ash Industry 기능 정의서

| 항목 | 값 |
|---|---|
| Last Updated | 2026-12-13 |

> `Last Updated` 는 문서 내용이 실제로 바뀐 날만 적는다. 시각은 적지 않는다.

---

## 서비스 개요

여러 AI 에이전트를 한 곳에서 운영하는 플랫폼이다. 브라우저(Web HUD)와 그 HUD 를 창 하나로 띄우는 데스크톱 앱(Electron)에서 같은 백엔드로 대화하고, 에이전트는 도구를 쓰고, 장기 기억과 약속(open loop)을 쌓고, 요청이 없어도 먼저 말을 건네고, 스케줄과 목표를 대화 밖에서 돌린다. 최상위 에이전트(main 과 정의 파일로 더하는 팀 에이전트)가 서로 일을 맡기고 묻는다.

에이전트의 정체성과 전용 도구는 플랫폼 밖에 둔다. main 의 이름, 말투, 음성은 프로필 설정(`ASH_PROFILE_SETTINGS_FILE`), 팀 에이전트는 정의 파일(`ASH_TEAM__DIR`), 전용 도구와 명령은 확장(`ASH_PLUGIN__EXTENSIONS_DIR`)이 맡는다. 저장소에는 예시(`examples/`)만 있다.

범위 밖: 여러 사용자의 계정 관리, 모바일 앱 빌드 결과(`/m/`)의 소스는 이 저장소의 `src/` 에 없다.

---

## 기능 목록

기능 ID 알파벳순.

| 기능 ID | 기능 | 진입점 | 상태 |
|---|---|---|---|
| `agent_conversation` | 최상위 에이전트끼리 일을 맡기고 되묻는 대화. 담당 에이전트가 있는 일은 먼저 위임한다 | `ask_agent` 도구, 모든 에이전트의 시스템 프롬프트 끝 팀 규칙 | 구현됨 |
| `agent_loop` | 한 턴의 LLM 호출과 도구 실행 반복 | ws `user_message` | 구현됨 |
| `agent_registry` | 정의 파일로 최상위 에이전트를 더하고 화면 브랜드를 바꾼다 | `GET /api/agents`, `GET /brand.js`, `ash-industry --agent <id>` | 구현됨 |
| `approval` | 위험한 도구 실행 전 사용자 승인과 "항상 허용" 규칙, 에이전트별 auto mode | ws `approval_request` / `approval_response`, 입력 독 AUTO, `/api/auto-approve` | 구현됨 |
| `budget` | 에이전트별 하루 추정 비용 상한. 닿으면 모델을 부르지 않고 턴을 닫는다 | `ASH_BUDGET__DAILY_USD`, `~/.ash/budget_spent.jsonl` | 구현됨 |
| `cli` | `ash-industry` 명령으로 Web HUD 백엔드를 띄우고 시작 세션을 고른다 | `ash-industry [--session <id>] [--agent <id>] [--host] [--port]`, `ash-industry --list-sessions` | 구현됨 |
| `desktop` | HUD 를 창 하나로 띄우고 트레이 상주, 전역 단축키, OS 알림, 공개 Release 자동 업데이트를 맡는 Electron 셸. GitHub Release 의 dmg 로 받는다 | `cd desktop && npm start`, Release 의 `AshIndustry-<버전>-<arch>.dmg`, 트레이 메뉴, 전역 단축키 | 구현됨 |
| `desktop_guide` | 사용자의 Mac 창에서 글자를 찾아 안내용 포인터로 가리킨다. 화면은 Mac 안에서만 읽고 모델에 보내지 않는다. 클릭과 입력은 하지 않는다 | desktop MCP 서버의 `point_at_text`, `clear_pointer`, `services/desktop_gateway`, `services/desktop_worker` | 구현됨 |
| `desktop_operator` | 사용자가 허용하고 승인한 Mac 앱에서 버튼을 누르고 글을 넣는다. 보내기, 삭제, 결제 같은 마지막 버튼은 가리키기만 한다 | desktop MCP 서버의 `start_app_task` 등 7개, `services/desktop_gateway`, `services/desktop_worker` | 구현됨(메모 앱으로 확인) |
| `docparse` | 행정문서(DOCX, XLSX, HWPX, PPTX, HWP 읽기, PDF 는 폼 필드만 쓰기)를 id 가 붙은 구조로 읽고, 서식을 유지한 채 지정한 곳만 고치거나 양식 템플릿을 채우고, 렌더하는 독립 파서 패키지 | `packages/docparse`(`docparse.inspect`, `apply`, `fill`, `render`) | 구현 중 |
| `docs_mcp` | 행정문서 MCP 서버. 문서 폴더의 문서를 읽고 편집 계획을 보인 뒤 승인된 계획만 새 파일로 저장하고, 등록한 양식 템플릿을 값으로 채운다. 어느 에이전트가 쓸지는 MCP 정책이 정한다 | docs MCP 서버의 `list_documents`, `inspect_document`, `plan_edit`, `apply_edit`, `render_document`, `list_templates`, `get_template_schema`, `register_template`, `fill_template`, `detect_fields`, `create_document`, `make_placeholder_copy`, `locate_spots` | 구현 중 |
| `effector` | 셸과 파일 도구를 백엔드 밖 프로세스(`ash-effector`)에서 돌린다. 승인된 호출마다 서명한 capability token(도구, 인자 지문, 만료)이 맞는 인자만 돈다 | `python -m ash_industry.effector serve`, `ASH_EFFECTOR__URL`, `keygen` | 구현됨 |
| `extension` | 확장 디렉터리의 파이썬 패키지가 에이전트 전용 도구와 슬래시 명령을 등록한다. 개인 도구를 플랫폼 밖에 둔다 | `~/.ash/extensions/<이름>/__init__.py` 의 `register(ctx)`, `ASH_PLUGIN__EXTENSIONS_DIR` | 구현됨 |
| `external` | 캘린더, 메일 같은 외부 변화를 주기적으로 읽어 성찰에 먹인다 | `~/.ash/external_sources/*.yaml` | 구현됨 |
| `focus` | 한 작업을 네 sub-agent 의 도움으로 끝까지 수행하는 모드 | `/focus <작업>` (Web HUD) | 구현됨 |
| `goal` | 맡긴 목표를 대화 밖에서 한 단계씩 진행하고 알릴 것만 알린다 | `/goal`, `goal` 도구 | 구현됨 |
| `ion` | 백엔드 밖의 컨테이너 Ion 이 플랫폼을 지켜보다 사고를 알리고(푸시, HUD ION 띠, 데스크톱 OS 알림) 답에 따라 재기동한다. 모바일 푸시의 버튼 답은 앱 저장소 쪽 | `GET /api/platform/metrics`, `GET /ion/status`, `POST /ion/incidents/{id}/respond`, `GET /ion/events` | 구현 중 |
| `journal` | 사고 로그를 성찰해 저널로 남긴다 | `/journal` | 구현됨 |
| `mcp` | MCP 서버의 툴을 에이전트 도구로 등록 | 설정 `mcp_servers` | 구현됨 |
| `mcp_policy` | MCP 도구마다 allow, ask, deny, 인자 고정, 시간당 상한, 에이전트 제한과 호출 기록 | `~/.ash/mcp_policy.yaml`, `/api/mcp/policy`, SET 화면 MCP 표 | 구현됨 |
| `memory` | 범위를 아는 장기 기억과 작업 기억의 저장, 회상, 공고화 | `/remember`, `/compact`, `recall_episodes` 도구 | 구현됨 |
| `memory_eval` | 메모리 기능별 평가와 외부 벤치마크 실행, RAG 대비 순이득(benefit, tax) 비교 | `uv run python -m ash_industry.memory.eval`, `scripts/experiments/memory_net_value.py` | 구현됨 |
| `migration` | jarvis-agent 로 쌓인 상태(`~/.jarvis`, `.env`, docker 볼륨, Postgres DB, 역할, 테이블 이름)를 새 이름으로 옮긴다 | `uv run python scripts/migrate_from_jarvis.py [--step ...] [--apply]` | 구현됨 |
| `multi_agent` | 서브 에이전트를 패턴(supervisor, hierarchical, market, blackboard)으로 조율 | `/orchestrate`, `orchestrate` 도구 | 구현됨 |
| `notify` | 먼저 건넨 말과 스케줄 결과를 슬랙, 디스코드, Web Push 로도 보낸다 | `GET /api/push/vapid`, `PUT /api/push/subscriptions`, `DELETE /api/push/subscriptions`, ws `voice_spoken` | 구현됨 |
| `openloop` | 대화에서 흘린 약속과 미완 작업을 추적하는 AGENDA | `GET /api/agenda`, `POST /api/openloops/{loop_id}`, `/openloop` | 구현됨 |
| `pet` | 에이전트 프로필마다 HUD 리액터를 작게 그린 데스크톱 펫. 한 선반(독)에 모여 있고 끌어 내면 독립 창이 된다. HUD 를 보고 있지 않을 때 에이전트별 상태, 승인, 말풍선을 보이고 그 자리에서 답한다 | 정의 파일 `pet`(기본 켜짐), SET 의 Desktop 카드 `펫`, 트레이 메뉴 `펫 보이기` | 구현됨 |
| `plugins` | 턴과 도구 호출 앞뒤에 끼우는 플러그인 훅 | `~/.ash/plugins/*.py` | 구현됨 |
| `policy` | 입력 검증, 인증, 정책, 샌드박스 4단계 보안 파이프라인과 접근 키 | `/api/*`, `/ws` 의 `Authorization` 헤더 또는 `token` 쿼리 | 구현됨 |
| `proactive` | 요청 없이 성찰해 먼저 말을 건네고 반응으로 임계치를 학습 | ws `proactive_message`, `proactive_feedback` | 구현됨 |
| `proactive_eval` | "먼저 말해야 했나" 사례로 proactive 정책을 잰다 | `uv run python -m ash_industry.core.proactive.eval` | 구현됨 |
| `procedures` | 성공한 작업을 작업 종류당 절차 하나로 증류하고 실패는 반성해 개정 초안으로 고치며, 승인된 절차를 도구와 스킬로 노출 | `/procedures` | 구현됨 |
| `release` | main 에 커밋이 들어오면 커밋 제목으로 다음 버전을 정해 버전 파일, 태그, GitHub Release, 데스크톱 앱을 만든다 | main 에 커밋, `uv run python scripts/release_version.py plan \| apply <버전>` | 구현됨 |
| `scheduler` | cron 반복 작업과 한 번 실행 작업을 돌리고 결과를 알린다 | `/schedule`, `schedule` 도구, `POST /api/schedules/{name}`, ws `reminder` | 구현됨 |
| `scorecard` | 벤치마크 9개를 모델별로 돌려 레이더 그림 하나로 main 에이전트 성능을 보인다 | `uv run python -m scripts.experiments.ash_scorecard --polygon <id>` | 구현됨 |
| `session` | 세션 목록, 만들기, 분기, 삭제, 이력, 내보내기, 비용 보고, 옛 데이터 정리 | `GET /api/sessions`, `POST /api/sessions`, `POST /api/sessions/{session_id}/branch`, `DELETE /api/sessions/{session_id}`, `GET /api/sessions/{session_id}/messages`, `/sessions`, `/branch`, `/export`, `/cost`, `/cleanup` | 구현됨 |
| `settings` | 화면에서 고칠 수 있는 설정 허용 목록을 settings.yaml 에 저장하고 비밀값을 가려 적용값을 보인다 | `GET /api/settings`, `PUT /api/settings`, `GET /api/health`, HUD `SET` 화면 | 구현됨 |
| `skills` | Markdown/YAML 명령 매크로를 `/스킬 인자` 로 펼친다 | `/<스킬 이름> <인자>`, `~/.ash/skills/*.md` | 구현됨 |
| `send_now` | 일하는 동안 보낸 말을 같은 턴(도구 결과 뒤)이나 다음 턴으로 건네고, 지금 보내기로 하던 일을 뒤로 넘기거나 멈춘다. 모든 에이전트 공통 | ws `user_message`(일하는 중), `send_now`, `queue_take`, HUD Ctrl(Cmd)+Enter, ↑, Esc | 구현됨 |
| `task_pattern` | 사용자가 알려 준 일하는 방식을 그 에이전트만 기억한다 | `remember_task_pattern` 도구, `/patterns` | 구현됨 |
| `thought` | 요청 시점과 성찰 시점의 inner thought, router 판정, 짧은 답 분류 | ws `inner_thought`, `thought_route`, `thought_end`, `reply_classify` | 구현됨 |
| `tools` | 파일, 셸, 검색, 웹 내장 도구와 파일 기반 사용자 도구 | `GET /api/tools`, `/tools`, `~/.ash/tools/` | 구현됨 |
| `turn_detach` | Dual-Channel: 오래 걸리는 턴은 작은 모델의 선응답으로 먼저 닫고 코어 모델은 뒤에서 이어 돌아 끝나면 답한다. 도는 작업은 HUD 리액터 둘레의 별로 보인다 | ws `user_message`(7.5초 넘는 턴), `connected.background_tasks`, ws `background_tasks` | 구현됨 |
| `polish` | 끝난 답을 에이전트의 개성과 업무 특성을 지키며 읽기 쉽게 윤문해 HUD 의 말풍선을 바꾼다. 기록은 원문 그대로다 | 설정 `polish`, ws `reply_polished` | 구현됨 |
| `usermodel` | 누적 기억에서 사용자 모델을 증류한다 | `/usermodel` | 구현됨 |
| `voice` | 서버와 브라우저 STT/TTS, 읽기 문구, 웨이크워드 | ws `voice_tts_request`, `voice_stt_submit`, 바이너리 프레임, `GET /api/voice/phrases/{name}` | 구현됨 |
| `upload` | HUD 채팅에 파일을 첨부해 에이전트에게 경로와 그림으로 건넨다 | 입력 독 📎, 끌어다 놓기, 붙여넣기, `POST /api/uploads`, ws `user_message.attachments` | 구현됨 |
| `web_hud` | 브라우저 HUD 화면 셸, 화면 전환(HUD, FLOW, SET), FastAPI 앱 기동 | `ash-industry`, `/` 화면 | 구현됨 |
| `workflow` | 에이전트 사이 위임을 관계 그래프로, 지금 세션의 위임을 시간과 토큰이 적힌 에이전트 지도로, 백그라운드 작업의 마지막 실행을 접힌 표로 보인다 | `GET /api/workflow?session=`, `GET /api/jobs`, ws `workflow_changed`, `job_changed`, HUD `FLOW` 화면 | 구현됨 |

---

## 기능별 상세

### agent_conversation: 최상위 에이전트 간 대화

**설명**: 최상위 에이전트가 다른 최상위 에이전트에게 일을 맡기거나 물어보고, 에이전트 쌍마다 이어지는 대화 세션에서 답을 받는다. 팀이 둘 이상이면 모든 에이전트의 시스템 프롬프트 끝에 위임 규칙(`TEAM_RULE`)과 자기를 뺀 팀 명단(id, 이름, 담당 설명)이 붙는다. 요청을 받으면 담당 에이전트가 있는지 먼저 보고, 있으면 직접 하지 않고 `ask_agent` 로 맡긴 뒤 답을 전한다(예: main 에게 문서 수정을 시키면 문서 담당에게). MCP 정책 `agents.<id>.servers` 가 막은 서버의 도구는 그 에이전트의 도구 목록에서도 빠져(`McpGate.hidden_tools`), 직접 하려다 막히는 대신 담당에게 맡긴다. 담당도 없고 자기 도구로도 할 수 없는 일(Mac 앱 조작 등)은 못 한다고 끝내지 않고 팀 총괄에게 맡긴다(`HAND_OVER_RULE`). 감시처럼 실행을 맡지 않는 에이전트는 정의 파일의 `hands_over: false` 로 이 규칙을 뺀다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `ask_agent` 도구 호출(받는 에이전트, 질문) | 받는 쪽의 `peer-<부른 쪽>-<받는 쪽>` 세션에서 한 턴을 돌린 답. Web HUD 에서는 그 세션이 세션 목록에 열린다 |

**처리 흐름**: `AgentRegistry` 가 프로필을 모두 모은 뒤 `agent_profile.team_rule` 로 에이전트마다 규칙과 명단을 만들어 `AgentProfile.with_team` 으로 붙이고(같은 규칙은 한 번만), `SessionBuilder.tool_registry` 가 정책이 막은 MCP 도구를 `never` 와 같이 뺀다. 위임 호출은 `agent_conversation.AskAgentTool` 에서 받을 수 있는 질문 규칙과 깊이 제한을 확인하고, 쌍 세션을 열어(Web 은 `WebState.open_peer_session`, 스케줄은 `AgentRegistry.open_peer_session`) 받는 쪽 `AgentSession.prompt` 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/agent_conversation.py` | app | `ask_agent` 도구와 에이전트 쌍 대화 세션 규칙 |
| `src/ash_industry/app/agent_profile.py` | app | 위임 규칙 `TEAM_RULE`, 총괄에게 넘기는 규칙 `HAND_OVER_RULE`, 팀 명단 `team_rule`, 프로필에 붙이는 `with_team` |
| `src/ash_industry/core/policy/mcp_gate.py` | core | `hidden_tools`: 에이전트가 어떤 인자로도 못 쓰는 MCP 도구 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_agent_conversation_agent_conversation.py` |
| 단위 | `tests/unit/test_agent_registry_agent_profile.py`(팀 규칙), `tests/unit/test_agent_registry_agent_registry.py`(정책으로 숨김) |
| 통합 | `tests/integ/test_agent_conversation.py` |

**제약과 미구현**: 에이전트끼리의 대화 세션은 Web HUD 세션 목록에 다른 세션처럼 보인다(`docs/view_spec.md`).

---

### agent_loop: 에이전트 턴 실행

**설명**: 사용자 입력 하나에 대해 LLM 호출과 도구 실행을 `max_turns` 안에서 반복하고, 스트리밍 이벤트를 화면에 보낸다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| ws `user_message{text}` | `agent_start`, `message_update`, `tool_execution_start`, `tool_execution_end`, `agent_end` 이벤트와 세션에 저장된 메시지 |
| ws `abort`, `ctrl+k` | 진행 중인 루프 중단 |
| 모델이 출력 상한(`max_tokens`)에 잘림(`stop_reason=length`) | 잘린 도구 호출은 실행하지 않고 "답이 출력 한도에 걸려 잘렸어요…" 를 답으로 내고 턴을 끝낸다. 말없이 빈 턴으로 끝나던 것(11-17 실측) |
| `uv run python -m scripts.experiments.tau2_bench --model M [--judge-model J] [--limit N] [--seed S]` | τ²-bench(airline, retail) 점수(스코어카드 Tool Use 꼭짓점). `run_vertex()` 가 `{score, n, raw, detail, errors}` 를 돌려주고 CLI 는 출력만 한다. 같은 (모델, 시뮬레이터, 과제, 설정)은 `~/.ash/benchmarks/tau2/cache/` 를 읽어 다시 부르지 않는다 |

**처리 흐름**: `ws_router` 에서 `AgentSession.prompt` 로, 보안 파이프라인, 스킬 확장, router 판정, 사고와 AGENDA 판단 띄우기, `AgentHarness.run`, `run_agent_loop`, `model_layer.stream`, 도구 실행기 순. 프로바이더나 저장소가 예외를 던져도 `AgentHarness.run` 이 `finally` 에서 실행 표시(`is_running`)를 풀어, 다음 턴이 실행 중으로 막히지 않는다.

**기록 시점**: 루프가 만든 메시지는 만드는 대로 세션 기록에 남는다. 도구 호출(assistant tool_use)은 도구를 돌리기 전에, 도구 결과는 돌아온 직후에, 넘침 정리문과 턴 안에서 건넨 말도 그 자리에서 남는다(`run_agent_loop` 의 `record`). 한 턴의 메시지는 같은 `turn_id` 로 남고 읽을 때 턴 단위로 되모인다(session 기능). 도구 실행 중에 백엔드가 죽으면 호출까지만 남으므로, 다음 턴의 `AgentHarness.history` 가 결과 없는 호출마다 "결과가 기록되기 전에 중단됐고 일부 실행됐을 수 있다" 는 오류 결과를 모델에만 붙인다. 도구를 다시 돌리지 않고 모델이 상태를 보고 판단한다. 아직 뒤에서 도는 턴(turn_detach)의 메시지는 그 턴이 끝날 때까지 다음 턴의 맥락에 넣지 않는다.

**프롬프트 배치**: 루프는 세션 동안 고정인 지시문(`system_prompt`)과 턴마다 바뀌는 덧붙임(`system_suffix`: 속생각 블록, 목표 규칙, 승인 규칙, Focus 덧붙임)을 `LLMContext` 의 다른 필드로 넘긴다. Anthropic 은 고정 지시문 블록에만 `cache_control` 을 두고 덧붙임을 그 뒤 캐시 없는 블록으로 보내, 속생각이 바뀌는 턴에도 도구 정의와 지시문 캐시가 살아 있다(전에는 한 문자열로 합쳐 턴마다 깨졌다). 시스템 메시지를 하나만 받는 OpenAI, Ollama, vLLM, Gemini 는 `full_system_prompt()` 로 고정 지시문 뒤에 덧붙임을 이어 보낸다(접두 캐시가 고정 부분까지 맞는다). 메모리 블록(`[핵심 사실]`, `[장기 기억]`)은 최근 턴 창 앞의 user 메시지라 턴마다 바뀌지만, 창(`stm_turns`)이 턴마다 미끄러져 메시지 접두는 어차피 바뀐다. 한 턴 안의 도구 호출 반복에서는 블록이 같아 캐시가 맞는다(운영 로그 gpt-4o-mini 14회 중 12회 적중, 미적중 둘은 세션 첫 호출).

**호출 측정**: 루프는 LLM 호출마다 `[Loop] llm call` 로그 한 줄을 남긴다. 필드는 모델, 첫 출력(글자, 생각, 도구 호출 조각)까지 걸린 초 `first_output_sec`, 전체 초 `total_sec`, `input_tokens`, `cache_read`, 부분별 글자 수 `prompt_chars` 다. `prompt_chars` 는 프롬프트에 놓이는 순서대로 `system`, `inner_thought`, `tools`, 메모리가 붙인 블록(`[핵심 사실]`, `[장기 기억]` 같은 첫 줄 머리말), role(`user`, `assistant`, `tool_result`)이다. OpenAI 는 `prompt_tokens` 에서 캐시 적중분(`prompt_tokens_details.cached_tokens`)을 빼 `input` 에, 적중분을 `cache_read` 에 둔다(Anthropic 과 같은 뜻).

**넘침 이어가기**: `max_turns` 의 마지막 차례까지 도구를 부르고 끝나면(다음 차례를 기다리는 도구 결과로 끝남) 루프가 바로 끊지 않는다. 도구 정의 없이 "한 것, 남은 단계, 지금까지의 답" 을 정리하는 LLM 호출을 한 번 하고, 그 정리를 기록에 남지 않는 지시로 매 호출 끝에 붙여 `max(1, max_turns // 2)` 차례를 더 돈다. 이어간 구간에서도 또 넘치면 두 번째 정리문을 답으로 돌려준다. 정리문은 화면에 흘리지 않고(두 번째만 답으로 보냄), 정리 호출이 실패하거나 비면 부른 도구 이름으로 만든 기본 정리문을 쓴다. 정리와 이어가기 지시는 항목 이름(한 것, 남은 단계, 지금까지의 답)만 고정하고, 내용과 답은 원래 요청의 언어와 답 형식을 따르게 한다(두 번째 정리문이 그대로 답이 되므로, 예전 문구로는 영어 요청에도 한국어 답이 나왔다). 중단 신호는 정리 호출 뒤에도 확인한다. 한 턴의 LLM 호출은 차례 `max_turns + max_turns // 2` 개(빈 답 재촉 포함 차례당 최대 두 번)와 정리 두 번이 상한이다. `agent_end.overflows` 가 넘친 횟수를 알리고, 하네스는 넘친 턴의 턴 일화 metadata 에 `overflow: true` 를 남긴다(실패 반성의 근거). `AgentLoopConfig.overflow_resume=False` 면 예전처럼 그 자리에서 끊는다. EMMA(arXiv 2610.35966) 의 overflow decomposition 을 한 에이전트 루프에 맞게 줄였다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/loop.py` | agent_layer | LLM 호출과 툴 실행을 반복하는 루프 본체. 만든 메시지를 `record` 로 바로 남기고, 결과 없는 도구 호출을 닫는 순수 함수(`close_open_tool_calls`) |
| `src/ash_industry/agent_layer/loop_overflow.py` | agent_layer | 넘침 판단, 이어갈 예산, 정리 지시와 기본 정리문(순수 함수) |
| `src/ash_industry/agent_layer/prompt_measure.py` | agent_layer | LLM 호출 입력을 시스템, 사고, 도구, 메모리 블록, role 별 글자 수로 나누고, 턴 일화에 남길 모델과 프롬프트 판(`turn_manifest`)을 만듦(순수 함수) |
| `src/ash_industry/agent_layer/harness.py` | agent_layer | 세션 이력, 작업 기억 변환, 이벤트 구독을 묶어 한 턴을 돌리는 래퍼. 턴마다 `turn_id` 를 만들어 기록하고, 모델이 볼 이력(`history`)에서 뒤에서 도는 턴을 빼고 중단된 호출을 표시한다 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_agent_loop_agent_types.py` |
| 단위 | `tests/unit/test_agent_loop_anthropic.py` |
| 단위 | `tests/unit/test_agent_loop_harness.py` |
| 단위 | `tests/unit/test_agent_loop_loop.py` |
| 단위 | `tests/unit/test_agent_loop_loop_overflow.py` |
| 단위 | `tests/unit/test_agent_loop_model_registry.py` |
| 단위 | `tests/unit/test_agent_loop_model_types.py` |
| 단위 | `tests/unit/test_agent_loop_ollama.py` |
| 단위 | `tests/unit/test_agent_loop_openai.py` |
| 단위 | `tests/unit/test_agent_loop_prompt_measure.py` |
| 단위 | `tests/unit/test_agent_loop_provider_base.py` |
| 단위 | `tests/unit/test_agent_loop_session.py` |
| 단위 | `tests/unit/test_agent_loop_stream.py` |
| 단위 | `tests/unit/test_agent_loop_vllm.py` |
| 통합 | `tests/integ/test_agent_loop.py`(넘친 턴이 이어가서 답하고 턴 일화에 `overflow` 를 남김. 도구 실행 중 끊긴 턴을 새 하네스로 재개하면 모델이 중단을 듣고 도구 부작용은 한 번만 난다). ws 턴 루프는 `tests/integ/test_web_hud.py` 시나리오가 함께 돈다 |
| 통합 | `tests/integ/test_crash_recovery.py`(기록 경계에서 죽었다 치고 다시 돌림. 호출을 적기 전에 죽으면 도구가 0번, 적은 뒤 결과 전에 죽으면 1번 돌고 다음 턴이 중단을 듣는다) |
| 실험 | `scripts/experiments/loop_overflow.py`(KramaBench archeology, legal 과제로 이어가기 전후 비교) |
| 실험 | `scripts/experiments/tau2_bench.py`, `tau2_score.py`, `tau2_tools.py`(τ²-bench 꼭짓점). 단위 테스트 `tests/unit/test_scorecard_tau2.py` |

**τ²-bench 꼭짓점**: sierra-research/tau2-bench v2.0.0(MIT) 의 airline, retail 데이터(DB, 과제, 정책)를 `~/.ash/benchmarks/tau2/src/tau2-bench-main/` 에 받는다(공식 저장소 tarball 에서 `data/tau2/domains/{airline,retail}` 과 `src/tau2` 만 풀었다). 표본은 공식 test split(airline 20, retail 40)에서 도메인마다 id 순 정렬 뒤 `random.Random(seed).sample` 로 20 개를 고르고 도메인을 번갈아 늘어놓는다(`--limit` 은 앞에서 자른다). 도메인 도구 30 개는 공식 코드를 평가 전용으로 옮긴 것이고(`tau2_tools.py`, 운영 도구 목록에는 없다), 큰 DB 를 과제마다 복사하지 않으려고 공유 DB 위에 바뀐 레코드만 복사하는 덮어쓰기 층에서 돈다. 에이전트는 운영 루프(`run_agent_loop`, `AgentLoopConfig()` 기본값, 넘침 이어가기 켬)에 공식 에이전트 지시문과 정책을 시스템 프롬프트로 주고, 사용자 시뮬레이터는 `judge_model`(기본 gpt-4o, temperature 0)이 공식 텍스트 지시문으로 말한다. 대화는 공식 첫 인사로 시작해 사용자가 `###STOP###`, `###TRANSFER###`, `###OUT-OF-SCOPE###` 를 말하면 끝나고, 공식 상한(200 단계, 도구 오류 10 회)에 닿으면 0 점이다. 보상은 공식처럼 끝난 DB 와 정답 행동을 적용한 DB 의 일치에 필요한 값의 전달을 곱한다. 공식과 다른 점은 셋이다. 전달 여부를 공식 기본(의미 판정 LLM) 대신 공식이 함께 두는 substring 방식으로 본다. retail 의 NL_ASSERTION(LLM 판정)은 짝을 이룬 `communicate_info` 값의 substring 으로 대신 본다. 시뮬레이터에 v2 언어 팩의 persona 문구를 넣지 않는다. score = pass^1 × 100, `detail` 에 도메인별 pass^1 과 문항당 LLM 호출 수, 입력, 출력 토큰(메인 모델과 시뮬레이터 따로)을 둔다.

**제약과 미구현**: 스케줄 작업(gpt-4o)의 첫 호출은 매시 캐시가 식은 뒤라 늘 미적중이고(둘째 호출만 적중), 이는 프롬프트 배치로 줄지 않는다. `/cost` 는 `cache_read` 를 비용에 넣지 않는다. 중단 표시는 기록에 남기지 않아 내보내기와 화면 이력에는 결과 없는 도구 호출이 그대로 보인다(`# ponytail`). 병렬 도구 실행은 모두 돌아온 뒤에 결과를 남기므로 그 사이 죽으면 그 묶음 전부가 중단으로 보인다. 모델 응답을 받는 중에 죽으면 사용자 말만 남고 다음 턴이 처음부터 다시 부른다(과금 두 번).

---

### agent_registry: 최상위 에이전트 등록

**설명**: `~/.ash/team/*.yaml` 정의 파일 한 장이 최상위 에이전트 하나가 된다. 에이전트마다 이름, 명언, 색, 모델, 개성, 도구 목록, 도구 경계(`ask`, `never`), 층별 기억 읽기 정책(`memory.read`), 데스크톱 펫 여부(`pet`, 기본 켜짐)를 갖고, 비운 항목은 main 설정을 이어받는다. `model` 은 모델 이름만 바꾸고 프로바이더, 키, 주소는 main 것을 쓴다. `max_tokens` 는 한 번의 답(도구 호출 인자 포함) 출력 상한을 main 값 대신 쓴다(긴 코드를 쓰는 에이전트는 16000 처럼 늘린다. 코드 여럿이 4096 에 잘렸다). `provider` 가 main 과 다르면 main 의 키와 주소를 넘기지 않고 그 SDK 의 환경변수 키(`OPENAI_API_KEY` 등)와 기본 주소를 쓴다(`agent_model`). Web HUD 는 세션 에이전트의 브랜드로 칠해진다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `GET /api/agents` | 최상위 에이전트 목록(main 먼저). 에이전트마다 `pet`(데스크톱 펫 창을 띄울지) |
| `GET /brand.js`, `GET /manifest.json` | main 에이전트의 워드마크, 명언, 색 |
| ws `?agent=<id>`, `ash-industry --agent <id>` | 그 에이전트가 맡는 새 세션. 모르는 에이전트면 ws 는 `4404`, 화면은 재접속하지 않고 `default` 로 한 번 옮긴다 |
| 루프 시작, 끝 | ws `agent_activity{active[]}` |
| 일하는 중에 다른 에이전트로 전환했다가 돌아옴 | 턴은 백엔드에서 계속 돈다. 다시 붙으면 `connected.in_flight` 로 진행 중인 턴(글, 도구 흔적)을 이력 뒤에 다시 그리고 끝날 때까지 입력을 막는다 |

**처리 흐름**: `agent_registry` 가 정의 파일을 읽어 에이전트마다 `AgentProfile` 과 `SessionBuilder` 를 들고, `agent_router` 와 `brand_router` 가 화면에 내주고, `agent_activity` 가 일하는 에이전트 변화를 방송하는 순. 전환할 때는 `turn_replay` 가 세션마다 진행 중인 루트 턴의 이벤트(연속 글 조각은 하나로 합침)를 들고 있다가 다시 붙은 연결의 `connected` 에 싣고, 화면은 이력을 다 그린 뒤 그것을 재생하고 그사이 온 라이브 이벤트를 잇는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/agent_registry.py` | app | 정의 파일을 읽어 에이전트별 프로필과 세션 빌더를 드는 레지스트리. 에이전트별 도구 레지스트리(`tool_registry`)도 준다 |
| `src/ash_industry/ui/web/router/agent_router.py` | ui | `GET /api/agents` |
| `src/ash_industry/ui/web/router/brand_router.py` | ui | `GET /brand.js`, `GET /manifest.json` 브랜드 주입 |
| `src/ash_industry/ui/web/agent_activity.py` | ui | 일하는 에이전트 집계와 `agent_activity` 방송 |
| `src/ash_industry/ui/web/turn_replay.py` | ui | 세션별 진행 중인 턴 이벤트를 모아 다시 붙은 화면에 `in_flight` 로 준다 |
| `src/ash_industry/ui/web/static/app/agents.js` | ui | 에이전트 목록, 전환 화살표의 일하는 중 표시, 세션 표식 색 |
| `src/ash_industry/ui/web/static/app/agent-nav.js` | ui | 구체 좌우 화살표와 구체 밀기로 에이전트 전환, 밀려 나가고 들어오는 애니메이션 |
| `src/ash_industry/ui/web/static/app/brand.js` | ui | 세션 에이전트의 이름, 명언, 색 적용 |
| `src/ash_industry/ui/web/static/app/session.js` | ui | 전환과 재접속 때 이력 뒤에 `in_flight` 재생, 그동안 온 이벤트를 붙잡았다 잇기 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_agent_registry_agent_activity.py` |
| 단위 | `tests/unit/test_web_hud_turn_replay.py` |
| 단위 | `tests/unit/test_agent_registry_agent_profile.py` |
| 단위 | `tests/unit/test_agent_registry_agent_registry.py` |
| 단위 | `tests/unit/test_agent_registry_brand_router.py` |
| 단위 | `tests/unit/test_agent_registry_infra_builder.py` |
| 통합 | `tests/integ/test_agent_registry.py` |
| 통합 | `tests/integ/test_approval.py`(일하는 중에 다른 세션으로 옮겼다 돌아오면 `in_flight` 와 기다리던 승인을 받고 턴을 끝낸다) |

**제약과 미구현**: 구체 색 섞기는 두 색까지다. HUD 의 AGENDA, ACTIVITY, SESSIONS 는 지금 보는 에이전트의 것만 보이고, 모든 에이전트를 한꺼번에 보는 보기는 FLOW 뿐이다(`docs/view_spec.md`). 턴 하나의 재생 이벤트는 1000건까지 모은다(넘으면 재생이 중간에서 멈춘다). 루프가 `agent_end` 를 보낸 뒤 답을 저장하기 전의 짧은 틈에 다시 붙으면 그 답은 새로고침 전까지 보이지 않는다.

---

### approval: 도구 실행 승인

**설명**: 승인이 필요한 도구를 실행하기 전에 사용자에게 묻고, "항상 허용"한 (도구, 패턴)은 에이전트별 규칙 파일에 남겨 다시 묻지 않는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 승인 필요 도구 호출 | ws `approval_request{id, command, reason, always_pattern, detail}` 을 세션의 연결 전부에 보낸다. `detail` 은 승인자가 펼쳐 보는 전체(`approval_rules.approval_detail`: bash 명령과 timeout, 쓰기 내용 앞 2000자, 바꿀 글과 바뀔 글, 그 밖은 비밀값 키를 가린 인자. 4000자 상한) |
| ws `approval_response{id, approved, always}` | 먼저 온 답 하나만 채택, `approval_resolved`. `always=true` 면 `approvals/<agent_id>.yaml` 에 패턴 저장 |
| 120초 무응답 | 거부로 처리, `approval_resolved{timeout:true}` |
| 요청 때 붙은 연결이 없음 | 화면이 한 번이라도 붙었던 세션(다른 에이전트로 옮겨 감)이면 기다리고, 돌아온 연결에 요청을 보낸다. 다른 세션을 보는 HUD 에는 `approval_waiting` 으로 "승인 대기 · 이동" 띠를 띄운다. 화면이 붙은 적 없는 세션(스케줄, 헤드리스)은 바로 거부 |
| `command` 가 `security.dangerous_commands` 에 걸리는 호출 | 묻지 않고 막는다. "항상 허용" 규칙보다 먼저 본다. 스케줄 작업과 목표 차례도 같다 |
| 승인 필요 도구 | `security.require_approval_for`, MCP 정책 ask 도구. 프로필 `boundaries.ask` 는 무인 실행(목표 차례, 스케줄, 먼저 해 두기)에서만 본다. 대화로 시킨 일은 이미 물은 것으로 본다. 그 에이전트의 auto mode 가 켜져 있으면 무인 실행도 `boundaries.ask` 도구를 빼지 않고 MCP ask 도구를 허용한다 |
| MCP `write`, `unknown` 도구와 `security.no_always_tools`(glob)에 걸리는 도구 | 승인 카드에 ALWAYS 가 없다(`always_pattern` 이 빈 문자열). MCP 는 저장되는 규칙이 `*`(어떤 인자든)라 한 번의 승인이 영구 허용이 되기 때문이다. 음성이나 옛 화면이 "항상" 으로 답해도 규칙 없이 이번 한 번만 허용(`source=approved`) |
| `security.hard_blocked_tools`(glob)에 걸리는 도구 | 규칙, auto mode, 승인보다 먼저 `blocked`(`source=hard_blocked`). 에이전트의 도구 목록에서도 빠진다(`SessionBuilder.tool_registry`). 스케줄 작업의 sandbox 도 같다 |
| 입력 독 AUTO, SET 의 AUTO MODE, `PUT /api/auto-approve/{agent}` | 그 에이전트의 auto mode 를 `~/.ash/auto_approve.yaml`(`ASH_SECURITY__AUTO_APPROVE_PATH`)에 저장. 켜지면 물을 호출을 묻지 않고 허용한다(위험 명령, MCP deny, `never` 는 그 앞에서 막힌다). 열린 세션도 다음 호출부터 따른다. 프롬프트의 승인 규칙 안내도 빠진다 |

**처리 흐름**: 도구 실행기에서 인자를 복사해 고정하고 `sandbox.decide` 로, 위험 명령 검사, MCP deny, 승인 필요 여부, `approval_rules` 대조, auto mode 확인, `SessionApprovals` 가 연결 전부에 요청, 첫 답 채택, `approval_rules` 저장, 판정과 근거를 `decision_log` 에 기록, allow 면 그 인자에 capability token 서명(effector 기능) 순. 대화 세션, 스케줄 작업, 목표 차례의 sandbox 가 같은 기록을 쓴다. 승인을 기다리는 사이 원본 인자가 바뀌어도 판정한 사본이 돈다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/policy/approval_rules.py` | core | "항상 허용" 규칙 YAML 저장과 대조, 승인 카드의 전체 내용(`approval_detail`, 순수 함수) |
| `src/ash_industry/core/policy/decision_log.py` | core | 결정 기록(`~/.ash/decisions.jsonl`, `security.decision_log_path`). sandbox 의 모든 판정을 에이전트, 도구, 인자 지문(값 없이 sha256 앞 16자), 판정, 근거(`dangerous`, `mcp_deny`, `no_approval_needed`, `mcp_allow`, `rule`, `auto`, `approved`, `always`, `denied`, `timeout`)로 한 줄씩. 성찰의 말할지 판정도 같은 파일(`proactive` 기능) |
| `src/ash_industry/core/policy/auto_approve.py` | core | 에이전트별 auto mode 저장소(깨진 파일이면 모두 꺼짐) |
| `src/ash_industry/core/policy/sandbox.py` | core | `decide` 의 auto mode 허용, `approval_tools` 는 auto mode 면 빈 목록, 하드 블록(`hard_blocked`), ALWAYS 제외(`allows_always`), `matches_any`(glob, 순수 함수) |
| `src/ash_industry/ui/web/session_registry.py` | ui | 세션 sandbox 에 그 에이전트의 auto mode 읽기 함수를 넣는다 |
| `src/ash_industry/ui/web/router/auto_approve_router.py` | ui | `GET /api/auto-approve`, `PUT /api/auto-approve/{agent}` |
| `src/ash_industry/ui/web/static/app/auto-mode.js` | ui | 입력 독 AUTO 토글과 SET 의 AUTO MODE 목록 |
| `src/ash_industry/ui/web/approvals.py` | ui | 세션 하나의 승인 요청을 연결 전부에 보내고 먼저 온 답을 쓴다 |
| `src/ash_industry/ui/web/static/app/approval.js` | ui | 승인 모달과 음성 답 해석(`parseApprovalAnswer`) |
| `src/ash_industry/ui/web/web_state.py` | ui | 세션별 브로커 생성, 승인 대기 목록(`waiting_approvals`)과 `approval_waiting` 방송 |
| `src/ash_industry/ui/web/static/app/approval-wait.js` | ui | 다른 세션의 승인 대기 띠, 누르면 그 세션으로 이동 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_approval_approval_rules.py` |
| 단위 | `tests/unit/test_policy_decision_log.py` |
| 단위 | `tests/unit/test_approval_approvals.py` |
| 단위 | `tests/unit/test_policy_sandbox.py`(하드 블록이 규칙과 auto mode 보다 앞, MCP 쓰기 도구와 glob 도구는 ALWAYS 없음) |
| 단위 | `tests/unit/test_policy_auto_approve.py` |
| 통합 | `tests/integ/test_approval.py` |
| 통합 | `tests/integ/test_auto_approve.py` |

**제약과 미구현**: auto mode 가 꺼진 에이전트의 무인 실행(스케줄, 목표 차례)은 `boundaries.ask` 도구를 빼고 돌고 MCP ask 도구는 묻지 않고 거부한다. 켜진 에이전트는 무인 실행에서도 허용하므로 그 에이전트의 스케줄과 목표가 메일 발송 같은 쓰기 도구를 사람 없이 부를 수 있다. 스케줄러는 작업의 에이전트마다 sandbox 를 두고 auto mode 를 실행 때마다 읽어, HUD 에서 바꾸면 다음 실행부터 따른다. 자동 허용한 호출은 로그(`[Sandbox] auto mode allowed`), 결정 기록(`source=auto`), MCP 도구면 호출 기록의 `auto` 줄로 남는다. 음성 승인 답에 부정어가 있으면 분류 없이 거부한다. 에어팟에서 승인 되읽기가 들리는지 실기기 확인 전이다(`TODO.md`).

---

### budget: 비용 상한

**설명**: 에이전트마다 하루에 쓸 수 있는 추정 비용(USD)을 두고, 루프가 모델을 부를 때마다 적고 부르기 전에 묻는다. 닿으면 모델을 부르지 않고 "오늘 쓸 수 있는 비용을 다 써서 여기서 멈춥니다" 로 턴을 닫는다. 대화 턴, 뒤에서 도는 턴, 스케줄 작업, 목표 차례, 에이전트끼리 위임, 기능 담당 sub-agent 전부 같은 원장을 쓴다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `ASH_BUDGET__DAILY_USD`(기본 0, 끔), `ASH_BUDGET__PATH`(기본 `~/.ash/budget_spent.jsonl`) | 0 보다 크면 원장을 만든다. 호출마다 `{ts, agent, usd}` 한 줄 |
| 모델 호출 | `estimate_cost`(`/cost` 와 같은 단가표)로 입력과 출력 토큰의 비용을 그 에이전트의 오늘 합에 더한다. 오류로 끝난 호출도 끊기기 전까지 프로바이더가 알려 준 만큼(`ErrorEvent.usage`. Anthropic 은 `message_start` 의 입력과 `message_delta` 의 누적 출력)은 더한다. 스케줄 작업의 재시도와 빈 답 재호출도 각각 센다 |
| 오늘 합이 상한 이상인 에이전트의 모델 호출 | 부르지 않는다. 턴 처음이면 답 없이, 도구 결과 뒤면 거기까지 하고 닫는 말이 답이 된다. 로그 `[Budget] blocked` |
| 날짜가 바뀜(컨테이너 로컬 시각) | 합이 0 부터 |

**처리 흐름**: `InfraBuilder.build_budget` 이 원장을 만들어 `AppServices.budget` 과 `SchedulerService` 에 주고, `AgentSession` 이 기억과 같은 에이전트 id(`memory_agent`, 없으면 `agent_name`, 없으면 main)로 `BudgetLedger.guard` 를 받아 `AgentHarness` 로, `run_agent_loop(budget=)` 가 호출 전 `exhausted`, 호출 뒤 `charge` 순. 기능 담당 sub-agent 와 뒤에서 도는 턴은 부모 에이전트의 합을 나눠 쓴다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/budget/budget_ledger.py` | core | 날짜와 에이전트별 합, jsonl 적기와 오늘 것만 다시 쓰기, 에이전트에 묶인 guard(`AgentBudget`) |
| `src/ash_industry/agent_layer/turn_budget.py` | agent_layer | 루프가 보는 guard 의 기본 클래스(상한 없음) |
| `src/ash_industry/agent_layer/loop.py` | agent_layer | 호출 전 `exhausted`, 호출 뒤 `charge`, 닿았을 때의 답(`BUDGET_REPLY`) |
| `src/ash_industry/app/infra_builder.py` | app | `build_budget` |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_budget_budget_ledger.py` |
| 단위 | `tests/unit/test_agent_loop_loop.py`(호출마다 적고 닿으면 턴을 닫음. 오류 호출은 알려 준 사용량만큼) |
| 단위 | `tests/unit/test_agent_loop_anthropic.py`(끊긴 스트림의 `ErrorEvent.usage`) |
| 통합 | `tests/integ/test_budget.py` |

**멱등**: 같은 호출은 한 번만 적힌다(루프가 호출마다 한 번 부른다). 원장 파일을 두 번 읽어도 오늘 합은 같다. 상한 0 이면 적지도 막지도 않는다.

**제약과 미구현**: 추정 비용이다(`/cost` 단가표, 캐시 읽기는 빼고 센다). 사고 모델(inner thought 와 성찰, 선응답, decision gate 의 말 생성, AGENDA 판단)과 루프의 정리 호출(`_summarize`)도 그 에이전트의 상한에 든다(`TurnBudget.charge_message`). 임베딩, 라우터와 decision model(토큰이 없는 HTTP 확률 끝점), 음성 번역은 세지 않는다(`# ponytail`). 취소된 호출(signal)과 OpenAI 의 중간 끊김은 프로바이더가 사용량을 안 줘 0 이다. `parent` 가 없는 정의(최상위 팀 에이전트, 부모 없는 sub-agent)는 제 이름으로 제 상한을 쓴다. 막힌 뒤에는 그 에이전트의 스케줄 작업과 목표 차례도 "멈춥니다" 답으로 끝난다. 원장은 파일 하나라 백엔드 프로세스가 둘이면 서로의 합을 모른다.

---

### cli: 명령줄 진입점

**설명**: `ash-industry` 명령 인자를 `StartupPlan` 하나로 정규화하고, 시작 세션을 고른 뒤 Web HUD 백엔드(uvicorn)를 띄운다. 화면은 브라우저나 데스크톱 앱이 연다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `ash-industry [--host] [--port]` | Web HUD 백엔드 기동(기본 `127.0.0.1:7777`). 예전 플래그 `--web` 도 받는다 |
| `ash-industry --session <id>` | 그 세션으로 연다. 세션을 만든 에이전트로 열린다 |
| `ash-industry --agent <id>` | 그 에이전트의 기본 세션(`default-<id>`, main 은 `default`)으로 연다. 모르는 에이전트면 목록을 출력하고 끝낸다 |
| `ash-industry --list-sessions` | 저장된 세션 목록 출력 |
| `ash-industry --help`, `ash-industry --version` | 도움말, 버전 |

**처리 흐름**: `cli_startup.parse_startup_plan` 에서 `build_app` 으로, `resolve_start_session` 이 세션 메타를 만들거나 읽고(`repo.create` 는 있으면 그대로), `web.startup.run_web` 순. 두 번 실행해도 같은 세션에 붙는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/ui/cli/cli_startup.py` | ui | 인자 정규화, 시작 세션 결정, 백엔드 기동 |
| `src/ash_industry/ui/web/startup.py` | ui | uvicorn 실행 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_cli_cli_startup.py` |
| 통합 | 없음. 기동은 `tests/integ/test_web_hud.py` 의 앱 조립이 대신 본다 |

**제약과 미구현**: 터미널 화면(TUI)은 없앴다. 터미널에서 대화하려면 브라우저나 데스크톱 앱을 쓴다.

---

### desktop: 데스크톱 앱

**설명**: Electron 셸이 Web HUD 를 창 하나로 띄운다. 백엔드는 그대로 docker compose 의 `ash-backend` 이고, 셸은 떠 있는지만 본다. 띄우는 것은 사용자(`docker compose --profile web up -d`)와 재기동은 Ion 의 몫이라 앱은 docker 를 모르고, 그래서 저장소 밖의 앱 번들로 받아 쓸 수 있다. 백엔드가 없으면 5초마다 다시 보다가 뜨면 붙는다. 창을 닫으면 트레이로 숨어 ws 를 열어 둬서 🔔 와 리마인더를 OS 알림으로 받는다. 전체 화면 창이면 전체 화면을 먼저 풀고 숨긴다(바로 숨기면 macOS 에 검은 전체 화면 공간이 남는다). 전역 단축키로 창을 앞으로 가져와 듣기를 연다. 공개 저장소(`ash-hun/Ash-Industry`)의 최신 Release 가 설치된 버전보다 새로우면 이 아키텍처의 zip 을 받아 앱 번들을 바꿔 끼우고, HUD 창이 트레이로 숨을 때나 트레이 메뉴에서 다시 시작하면 새 버전이 뜬다. 서명이 없는 앱이라 `electron-updater` 의 macOS 경로(서명 검증)는 쓰지 않는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| GitHub Release 의 `AshIndustry-<버전>-<arch>.dmg` | Applications 에 끌어 넣고 처음 한 번 Gatekeeper 를 푼다(README). Apple Silicon 은 arm64, Intel 은 x64 |
| `cd desktop && npm install && npm start` | 저장소에서 바로 띄우기. 두 번째 실행은 첫 창을 앞으로 가져온다 |
| `cd desktop && npm run dist` | 이 기계에서 dmg, zip 빌드(`desktop/dist/`, 서명 없음) |
| 전역 단축키(기본 macOS `Command+Control+Shift+Enter`, 그 밖 OS `Control+Alt+Shift+Enter`) | 창을 앞으로, HUD 로 돌아가 듣기 토글. 기본값은 `desktop_settings.defaultHotkey(platform)` 이 정한다 |
| 트레이 메뉴 | 열기, 듣기 시작, 펫 보이기 또는 펫 숨기기, (업데이트가 있으면) `vX.Y.Z 받기`, `받는 중…`, `vX.Y.Z 으로 다시 시작`, 종료 |
| HUD `SET` 화면의 Desktop 카드 | 단축키, 로그인 때 자동 실행, 백엔드 주소(루프백만), 펫(`off`, `away`, `always`), 자동 업데이트(기본 켜짐) 저장 |
| 백엔드에 붙은 직후와 6시간마다 | `GET https://api.github.com/repos/ash-hun/Ash-Industry/releases/latest`(10초 제한). `tag_name` 이 `app.getVersion()` 보다 크면(숫자 셋 비교. 로컬 빌드의 `0.9.1-pet.4` 도 `0.10.0` 으로 올라간다) 자동 업데이트가 켜져 있을 때 `AshIndustry-<버전>-<arch>.zip` 을 `userData/updates/` 에 받아(허용 호스트 `api.github.com`, `github.com`, `*.githubusercontent.com`(자산 리다이렉트 호스트가 `objects`, `release-assets` 로 바뀐다), 크기 대조) `ditto` 로 풀고 `/Applications/Ash Industry.app` 을 옆으로 민 뒤 새 번들을 둔다. 실패하면 옛 번들을 되돌린다. HUD ACTIVITY 에 `desktop · vX.Y.Z 받음 …` 한 줄. 꺼져 있으면 확인만 하고 트레이에 `받기` 항목 |
| 받아 둔 뒤 HUD 창을 닫음(트레이) 또는 트레이 `다시 시작` | `app.relaunch()` 로 새 버전이 뜬다. 저장소에서 바로 띄운 앱(`npm start`)은 번들이 없어 업데이트하지 않는다 |
| HUD `SET` 화면의 RESTART BACKEND | 저장했지만 반영되지 않은 설정이 있을 때 Ion(`POST /ion/restart`)으로 백엔드 재시작. 브라우저에서도 된다 |

**처리 흐름**: `main.js` 에서 `BackendProbe.alive`(`/api/health`)가 참이 될 때까지 5초마다 보고(그동안 `loading.html` 부팅 화면. 단계는 `desktop:boot-stage` IPC 로 보내고, 백엔드가 응답하면 `boot_sequence.planExit` 대로 처음 뜬 뒤 2초가 될 때까지 머문 뒤 0.6초 어두워지고 주소를 연다. 움직임 줄이기면 기다리지 않는다), `BrowserWindow` 가 백엔드 주소를 열고 `preload.js` 가 `window.ashDesktop` 만 넘기는 순. 화면 쪽은 `desktop.js` 가 단축키 신호를 `voice-ui.listenNow` 로 잇는다. 배포는 `release.yml` 이 Release 를 만든 뒤 `desktop.yml` 을 불러(workflow_call. 워크플로 토큰이 만든 Release 는 `on: release` 를 깨우지 않는다) macOS 러너에서 electron-builder 로 arm64, x64 dmg 와 zip 을 만들어 같은 Release 에 올리고 설치 안내를 한 번 붙인다. 손으로는 Actions 의 Desktop 에서 태그를 넣어 돌린다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `desktop/main.js` | desktop | 창, 트레이, 단일 인스턴스, 전역 단축키, 권한(마이크와 알림은 백엔드 출처만), 이동 제한, 펫 창과 HUD 창 사이 IPC 중계, 업데이트 확인 주기와 재시작 시점 |
| `desktop/app_updater.js` | desktop | `AppUpdater`: 최신 Release 확인, zip 받기(리다이렉트 5회, 크기 대조), 풀어서 번들 바꿔 끼우기, 상태 알림 |
| `desktop/update_rules.js` | desktop | 순수 규칙: 버전 비교, 아키텍처별 자산 고르기, 허용 호스트, 실행 파일에서 번들 경로 |
| `desktop/window_hide.js` | desktop | 창 닫기를 트레이로 숨기기로. 전체 화면이면 풀린 뒤 숨긴다 |
| `desktop/preload.js` | desktop | `window.ashDesktop` 브리지(contextIsolation, sandbox). HUD 와 펫 페이지가 같은 브리지를 쓴다 |
| `desktop/backend_probe.js` | desktop | 백엔드 응답 확인(`/api/health`, 3초 제한) |
| `desktop/desktop_settings.js` | desktop | 셸 설정(단축키, 자동 실행, 백엔드 주소, 펫 모드와 자리, 자동 업데이트) 검증과 원자적 저장(`userData/settings.json`) |
| `desktop/loading.html` | desktop | 부팅 화면(로고, 단계별 부팅 로그, SYSTEM ONLINE)과 실패 안내 |
| `desktop/boot_sequence.js` | desktop | 부팅 단계 순서와 최소 표시, 어두워지는 시간 계산(순수) |
| `desktop/userdata_migration.js` | desktop | 이름이 바뀐 앱의 설정 파일을 옛 userData(`Jarvis`, `jarvis-desktop`)에서 한 번만 복사(덮어쓰지 않음) |
| `desktop/icons/icon.svg`(원본), `icon.png`, `trayTemplate.png`, `trayTemplate@2x.png` | desktop | 앱(Dock) 아이콘은 Ash 심볼, 트레이는 macOS 템플릿 이미지(단색) |
| `desktop/package.json`, `desktop/package-lock.json` | desktop | Electron 과 electron-builder 버전 고정, `build` 블록(appId, dmg와 zip, 아이콘, 서명 없음, 마이크 문구) |
| `.github/workflows/desktop.yml` | ci | `release.yml` 이 workflow_call 로 불러(또는 손으로 태그를 넣어) dmg, zip 을 빌드해 Release 에 올린다 |
| `src/ash_industry/ui/web/static/app/desktop.js` | ui | 브리지가 있을 때만 단축키를 듣기로 잇고 업데이트 진행을 ACTIVITY 에 남긴다 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `desktop/test/desktop_settings.test.js` (`npm test`) |
| 단위 | `desktop/test/window_hide.test.js` (`npm test`) |
| 단위 | `desktop/test/backend_probe.test.js` (`npm test`) |
| 단위 | `desktop/test/boot_sequence.test.js` (`npm test`) |
| 단위 | `desktop/test/userdata_migration.test.js` (`npm test`) |
| 단위 | `desktop/test/update_rules.test.js` (`npm test`. 버전 비교, 자산 고르기, 허용 호스트, 번들 경로) |
| 통합 | 없음. 창, 트레이, 단축키, 실제 업데이트는 손으로 확인한다 |

**제약과 미구현**: Apple Developer Program 에 가입하지 않아 서명과 공증이 없다. 받은 앱은 처음 한 번 `xattr -dr com.apple.quarantine "/Applications/Ash Industry.app"` 이나 시스템 설정의 "그래도 열기"로 푼다(`# ponytail`, 가입하면 공증 단계만 더한다). 자동 업데이트는 번들을 통째로 바꾸는 방식이라 받는 동안 이 아키텍처 zip(약 130MB)을 다 받는다. 앱은 백엔드를 띄우지 않는다. Web Push(서비스 워커)는 Electron 에서 돌지 않아 앱이 떠 있을 때만 알림을 받는다. Electron 의 브라우저 음성 인식은 Google 키가 없어 `network` 오류로 끝나고, 그때 서버 STT 로 넘어간다(`voice`). 이동 제한 때문에 창 안의 바깥 링크는 기본 브라우저로 열린다.

---

### desktop_guide: 화면 안내

**설명**: "다크 모드 어디서 켜?" 처럼 물으면 에이전트가 찾을 글자를 정하고, macOS 앱 `Ash Desktop Gateway`(`services/desktop_gateway`)가 그 앱의 창을 Mac 안에서 읽어 그 자리에 안내용 포인터를 띄운다. 창의 그림, 제목, 읽은 글은 모델에도 로그에도 남기지 않는다. 컨테이너는 Mac 화면을 볼 수 없어 호스트 워커(`services/desktop_worker`, 127.0.0.1:8772)가 MCP 로 요청을 받아 게이트웨이의 소켓으로 옮긴다. macOS 화면 기록 권한은 게이트웨이만 갖고 워커에는 아무 권한도 주지 않는다. 그림과 읽은 글은 게이트웨이 밖으로 나가지 않는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `point_at_text(texts, app?, nth?)` | 그 앱의 창에서 `texts`(1~8개, 맞을 것 같은 순서)를 찾아 포인터를 띄우고, 앱 이름, 찾은 `texts` 항목, 같은 글이 몇 곳인지만 돌려준다. `app` 을 비우면 HUD 를 뺀 맨 앞 창. 실제 마우스는 움직이지 않는다. 포인터는 15초쯤 뒤 사라진다 |
| 글자가 없음 | 포인터를 띄우지 않고 "보이지 않는다"만 돌려준다. 화면에 있는 다른 글은 주지 않는다 |
| `clear_pointer()` | 포인터를 지운다. 없으면 그대로 |
| 비밀번호 관리 앱(1Password, 암호, 키체인 접근 등)과 `DESKTOP_EXCLUDED_APPS` | 읽지 않고 거절 |
| 창이 닫힘, 다른 스페이스, 다른 창에 가림 | 가리키지 않고 이유와 다음 할 일을 오류로 돌려준다 |
| 메뉴에서 화면 조작을 껐거나, 화면이 잠겼거나, 게이트웨이가 꺼졌거나, 화면 기록 권한이 없음 | 읽지 않고 이유를 오류로 돌려준다. 메뉴에서 끄면 떠 있던 포인터도 지운다 |
| 접근 키가 없거나 틀림 | 401. 키 없이는 워커가 뜨지 않는다 |
| 알림 실행(`run_kind: notify`)과 성찰의 자율 행동 | 도구를 쓸 수 없다. 두 도구 모두 읽기가 아닌 것으로 표시해 정책의 `write` 로 다룬다 |

**처리 흐름**: 백엔드 `MCPToolWrapper` 가 호출마다 워커에 붙는다. `desktop_server` 가 접근 키를 보고 `GatewayClient` 로 `point` 요청을 보내면 `GuideService.point` 가 받는다. `chooseWindow` 로 창을 고르고, `WindowCamera.full` 로 원래 크기의 그림을 메모리에 받아, `ScreenReader` 가 macOS 글자 인식(Vision)으로 글과 자리를 읽는다. `findText` 는 똑같은 줄, 글을 품은 줄, 비슷한 줄(획 하나 오인식) 순으로 찾는다. 창 목록을 다시 받아 옮겨졌거나 가려졌는지 보고(`isCovered`) 그 자리로 포인터(`AgentCursor`)를 옮긴다. 그림과 읽은 글은 호출이 끝나면 버린다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `services/desktop_gateway/Sources/GatewayRules/ScreenRules.swift` | Mac 앱 | 순수 규칙: 창 고르기, 비밀번호 앱, 글자 찾기, 가림, 포인터 글 |
| `services/desktop_gateway/Sources/ScreenGuide/GuideService.swift` | Mac 앱 | 창 읽기부터 가리키기까지의 순서, 모델에 줄 답 |
| `services/desktop_gateway/Sources/AppControl/ScreenReader.swift`, `WindowCamera.swift`, `AgentCursor.swift` | Mac 앱 | 창 목록, 원래 크기로 찍기, 글자 인식(뜰 때 미리 올린다), 포인터 그림 |
| `services/desktop_worker/desktop_worker/desktop_server.py` | 호스트 워커 | MCP 도구 둘, 접근 키 검사, 거절 사유를 모델에 전달 |
| `services/desktop_worker/desktop_worker/worker_config.py` | 호스트 워커 | `DESKTOP_PORT`, `DESKTOP_HOME`, `DESKTOP_ACCESS_KEY`, `DESKTOP_GATEWAY_SOCKET`, `DESKTOP_EXCLUDED_APPS`, `DESKTOP_SKIP_APPS`. launchd 로 띄우면 `~/.ash/desktop-worker/worker.env` 에 적는다 |
| `services/desktop_worker/setup.sh`, `run.sh`, `install-launchd.sh` | infra | 환경 설치, 접근 키 생성, 로그인 때 실행 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `services/desktop_gateway/Tests/GatewayRulesTests/ScreenRulesTests.swift`, `ScreenGuideTests/GuideServiceTests.swift`(`swift test`, macOS), `services/desktop_worker/tests/test_worker_config.py` |
| 통합 | `services/desktop_gateway/Tests/ScreenGuideTests`(읽기부터 가리키기까지, 화면은 대역), `services/desktop_worker/tests/test_desktop_server.py`(접근 키, 도구 둘, 요청 전달, 거절 글) |

**멱등**: `setup.sh` 와 `install-launchd.sh` 는 다시 돌려도 같은 상태다. 있는 키는 바꾸지 않는다. 같은 자리를 두 번 가리키면 포인터는 하나다.

**제약과 미구현**: 질문, 앱 이름, 찾는 글, 찾았는지와 몇 곳인지는 모델 제공자에게 가고 대화 기록에 남는다. 글자 없는 아이콘은 찾지 못하고, 스위치는 옆의 이름을 가리킨다. 화면에 적힌 내용을 묻는 질문에는 답하지 못한다. 게이트웨이가 뜬 뒤 첫 인식은 15초쯤 걸려 미리 올리고, 올린 뒤 메모리를 200MB 쯤 쓴다. auto mode 가 켜진 에이전트는 묻지 않고 찾는다. `run_kind: act` 로 적은 예약 작업도 쓸 수 있다. 비밀번호 앱은 이름과 번들 ID 로, `DESKTOP_EXCLUDED_APPS` 는 이름으로만 가린다. 같은 사용자로 도는 다른 프로그램도 소켓에 포인터를 띄워 달라고 할 수 있지만, 돌려받는 것은 찾았는지와 몇 곳인지뿐이고 그림은 나가지 않는다. 클릭과 입력, 연속 화면, 여러 자리 표시는 없다.

---

### desktop_operator: 화면 조작

**설명**: "메모에 장보기 목록 적어 줘" 처럼 시키면 에이전트가 허용된 앱을 열어 버튼을 누르고 글을 넣는다. 손쉬운 사용 권한은 macOS 앱 `Ash Desktop Gateway`(`services/desktop_gateway`) 하나만 갖고, 허용 여부도 전부 그 앱이 정한다. 백엔드, 워커, 다른 프로그램은 요청만 할 수 있고 누가 보냈든 같은 검사를 거친다. 마우스와 키보드 신호를 만들지 않고 화면 요소에 직접 동작을 시키므로 Enter 나 단축키가 나갈 길이 없다.

**판정 순서**

| 순서 | 검사 | 거절하는 때 |
|---|---|---|
| 1 | 준비 | 메뉴에서 껐음, 손쉬운 사용 권한 없음, 화면 잠김, 다른 작업이 도는 중 |
| 2 | 금지 앱 | 터미널, 코드 편집기, 비밀번호 앱, 시스템 설정, 자동화 앱, CuaDriver, HUD 앱, 게이트웨이. 목록에 있어도 거절 |
| 3 | 허용 목록 | 고유 ID 와 개발사 서명 조건이 모두 맞지 않음. 목록을 읽지 못하면 전부 거절 |
| 4 | 작업 승인 | Touch ID 나 로그인 암호로 작업마다 한 번. auto mode 와 무관하다. 거절하면 60초 동안 다시 묻지 않는다 |
| 5 | 동작 | 앱에 허용하지 않은 동작, 비밀번호 칸, 한 줄 칸의 줄바꿈, 허용하지 않은 사이트, 시간(기본 5분, 최대 15분)이나 100번을 넘음 |
| 6 | 실행 직전 | 서명, 버튼 이름, 허용 목록이 그 사이 바뀜, 사용자가 그 앱을 직접 씀 |

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `list_allowed_apps()` | 허용한 앱과 동작, 화면 글을 읽을 수 있는지, 허용 사이트 |
| `request_app(app)` | Mac 에 허용 목록 창을 띄우고 그 앱을 올려 둔다. 사용자가 본인 확인을 거쳐 저장해야 쓸 수 있다 |
| `start_app_task(app, goal, minutes?, url?)` | 승인되면 앱을 열고 작업 번호를 준다. 25초 안에 답이 없으면 "승인 대기"이고, 같은 인자로 다시 부르면 이어 기다린다. 도는 작업과 같은 인자면 같은 번호 |
| `find_in_app(task, texts)` | 몇 곳에 있는지, 종류와 어림 자리. 찾지 않은 글은 주지 않는다 |
| `run_in_app(task, steps, finish?)` | 누르기와 입력을 10개까지 차례로 한다. 검사는 동작마다 따로 하고, 막히면 거기서 멈춰 어디까지 했는지 알린다. 누른 뒤의 입력은 화면이 바뀐 다음에만 한다(2초 안에 안 바뀌면 입력하지 않는다). 같은 이름이 여럿이면 켜진 것, 커서가 있는 칸, 하나뿐인 버튼이나 메뉴를 고르고 그래도 여럿이면 자리를 알려 준다. 마지막 버튼과 확인 창의 버튼(취소, 닫기 제외)은 테두리로 가리키고 멈춘다. 입력은 칸의 끝에 넣고 이미 적힌 글은 덮어쓰지 않는다. `finish` 면 다 한 뒤 작업을 끝낸다 |
| `read_app(task)` | 화면 글(12,000자까지). 그 앱에 "화면 글을 Anthropic에 보내기" 를 켰을 때만 |
| `finish_app_task(task)` | 작업을 끝낸다. 이미 끝났으면 그대로 |

**처리 흐름**: 백엔드가 MCP 로 `desktop_worker` 를 부르고, `GatewayClient` 가 `~/.ash/desktop-gateway/gateway.sock`(0600, 같은 사용자만)으로 한 줄 JSON 을 보낸다. `TaskService` 가 동작마다 허용 목록을 다시 읽고 `AppDriver` 로 화면을 새로 읽어, `judgePress`, `checkType` 이 허용한 것만 실행한다. 누르거나 입력하기 전에 에이전트의 커서(`AgentCursor`)가 그 자리로 움직인다. 화면에 그린 그림이라 사용자의 마우스는 움직이지 않고, 조작 중인 앱 창이 있는 데스크탑에만 보인다. 앱을 앞으로 가져오지 않으므로 사용자는 다른 앱이나 다른 데스크탑에서 일할 수 있다. 조작 중인 앱을 사용자가 직접 쓰면 작업이 끝나고, 이어서 하려면 다시 승인받는다.

**작업 화면 보기**: 작업이 도는 동안 HUD 왼쪽 열의 LIVE 카드에 조작 중인 앱 창이 1초에 네댓 장씩 보인다. HUD 가 `GET /api/desktop/live` 를 부르면 `DesktopLive` 가 워커의 `/live` 로, 워커가 게이트웨이의 `frame` 으로 옮긴다. 게이트웨이가 승인된 작업이 도는지, 그 앱에 "HUD에 화면 보이기"(기본 꺼짐)를 켰는지 장마다 다시 보고, 그 창 하나만 찍어(`WindowCamera`) 에이전트 커서를 그려 넣는다. 다른 데스크탑에 있는 창도 찍힌다. 그림은 모델에 보내지 않도록 MCP 도구로 내지 않고, 파일과 대화 기록에도 남기지 않는다. 작업이 끝나거나 멈추면 그림도 바로 끊긴다. HUD 의 카드와 크게 보기는 마지막 장면을 두고 사용자가 닫을 때까지 남는다. 설정 `live.auto_close`(SET 의 "자동 모달 닫힘", 기본 꺼짐)를 켜면 4초 뒤 스스로 닫는다. 작업 중에 닫으면 그 작업 동안은 다시 뜨지 않는다.

**브라우저 화면**: 탭과 주소창에는 허용하지 않은 사이트가 비치므로 창 전체를 보이지 않는다. `PageReader` 가 그 창의 웹페이지 주소와 자리를 읽고, `shownPage` 가 허용한 사이트의 페이지를 고르면 그 자리만 잘라 보인다. 찍고 0.1초 뒤 주소와 자리를 다시 보아 달라졌으면 그 그림을 버린다. 허용하지 않은 페이지가 앞에 있거나 그 자리에 겹치면 그림 대신 안내 한 줄이 나온다

**허용 목록**: 게이트웨이가 만든 키체인 항목에 둔다. 메뉴 막대의 "허용 앱 목록" 창에서만 바꾸고, 저장할 때 Touch ID 나 암호를 묻는다. 새 앱은 찾기만 켜진 채로 들어간다. 개발사 서명이 없는 앱은 넣을 수 없다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `services/desktop_gateway/Sources/GatewayRules/` | Mac 앱 | 순수 규칙: 금지 앱, 허용 앱 찾기, 사이트, 이름 찾기, 마지막 버튼, 입력, 화면 안내의 창과 글자 찾기, 브라우저에서 보일 자리(`PageRules`) |
| `services/desktop_gateway/Sources/TaskApproval/` | Mac 앱 | 작업 하나의 승인, 시간과 횟수, 멈춤(`TaskService`), 본인 확인(`OwnerCheck`) |
| `services/desktop_gateway/Sources/AllowlistStore/` | Mac 앱 | 허용 목록 저장, 앱 파일에서 서명 조건 읽기 |
| `services/desktop_gateway/Sources/AppControl/` | Mac 앱 | 앱 열기, 요소 읽기, 누르기, 글 넣기, 테두리. 창 찍기, 브라우저 페이지 자리(`PageReader`). 손쉬운 사용과 화면 기록 권한을 쓰는 유일한 곳 |
| `services/desktop_gateway/Sources/GatewayApp/` | Mac 앱 | 소켓, 요청 검사, 메뉴 막대, 허용 목록 창, 동작 기록(`~/.ash/desktop-gateway/actions.jsonl`) |
| `src/ash_industry/app/desktop_live.py` | service | 워커에서 그림 한 장을 받아 넘긴다(`DesktopLive`) |
| `src/ash_industry/ui/web/router/desktop_router.py`, `static/app/live-view.js` | ui | `GET /api/desktop/live`, LIVE 카드와 크게 보기 |
| `services/desktop_gateway/build.sh` | infra | 빌드, 인증서 서명, `/Applications` 설치, 로그인 때 실행 |
| `services/desktop_worker/desktop_worker/gateway_client.py`, `operator_tools.py` | 호스트 워커 | 게이트웨이에 요청 전달, MCP 도구 7개 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `services/desktop_gateway/Tests/GatewayRulesTests`, `AllowlistStoreTests`(`swift test`, macOS), `tests/unit/test_desktop_operator_desktop_live.py` |
| 통합 | `services/desktop_gateway/Tests/TaskApprovalTests`(승인부터 실행까지, 앱 조작은 대역), `services/desktop_worker/tests/test_gateway_client.py` |

**멱등**: `build.sh` 는 다시 돌려도 같은 상태이고(직접 연 게이트웨이가 떠 있어도 내리고 새 것으로 바꾼다) 서명의 신원도 같아 권한이 유지된다. 시작과 끝내기는 다시 불러도 같다. 누르기와 입력은 부를 때마다 실행된다(`# idempotent`).

**제약과 미구현**: 이름을 알려 주지 않는 버튼은 누르지 못한다. 다른 데스크탑의 창을 찾고 커서를 거기 놓는 데는 macOS 의 비공개 함수를 쓴다(`WindowFinder`, `SpacePlacer`, `# ponytail`). 다른 앱의 창을 데스크탑 사이로 옮기는 것은 macOS 가 막아, 앱이 열릴 데스크탑은 사용자가 Dock 에서 정한다. "다음" 처럼 평범한 이름이 실제로는 전송이나 삭제인 버튼은 가리지 못하므로 앱마다 "직접 누를 버튼" 을 더한다. 같은 사용자로 도는 프로그램이 키체인 항목을 지우고 새로 만들면 목록을 바꿔 놓을 수 있지만, 금지 앱과 작업 승인은 그대로 걸린다. 어느 에이전트가 쓸 수 있는지는 MCP 정책(`mcp_policy.yaml` 의 `agents`)과 프로필의 `tools` 가 정하고, 못 쓰는 에이전트는 `ask_agent` 로 쓸 수 있는 에이전트에게 맡긴다. 작업은 Mac 전체에서 한 번에 하나다. 브라우저의 주소창과 탭은 조작하지 않는다. LIVE 의 브라우저 화면에는 허용한 페이지 안에 끼워진 다른 사이트의 틀(광고 등)도 함께 보인다. LIVE 카드는 어느 에이전트가 시킨 작업이든 열린 HUD 전부에 뜨고(WS `desktop_task`), HUD 접근 키가 있으면 다른 기기에서도 보인다. 동작 기록에는 요청한 버튼 이름과 앱 이름이 남고 입력한 글과 읽은 글은 남지 않는다. 다른 사람에게 앱을 나눠 주려면 Developer ID 인증서와 공증이 필요하다.

---

### docparse: 행정문서 파서
| 단위 | `desktop/test/window_hide.test.js` (`npm test`) |

**설명**: 행정문서를 포맷과 무관한 구조(IR)로 읽고, 편집 계획을 서식을 유지한 채 적용하고, 결과를 검증하고, HTML, PDF, PNG 로 렌더하는 파서. uv workspace 의 독립 패키지(`packages/docparse`, 자기 버전과 테스트)라 ash_industry 를 모르고, 에이전트와 MCP 서버는 공개 API(`inspect`, `apply`, `preview`, `verify_edit`, `fill`, `verify_fill`, 템플릿 스키마 함수, `detect_fields`, `render`, `locate`, `to_html`)와 IR 만 본다. 포맷을 더할 때는 `FormatAdapter`(inspect, replace, fill, paint, to_html) 하나를 더하고 `parser_registry` 에 적는다. 지금은 DOCX, XLSX, HWPX, PPTX, PDF. `.hwp` 는 읽어서 결과를 HWPX 로 쓰고, PDF 는 본문을 읽기만 하고 AcroForm 폼 필드만 채운다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `inspect(path)` | `Document`: 본문 문단 `p<n>`(run 포함), 표 `t<i>`, 셀 `t<i>r<r>c<c>`, 셀 안 문단 `t<i>r<r>c<c>p<k>`. 같은 파일은 같은 id. XLSX 는 시트 하나가 표 하나이고 셀에 주소(`B3`)가 붙는다. HWPX 는 DOCX 와 같은 id 이고(본문 문단마다 `p<n>`, 표가 든 문단도 하나), 병합 칸은 왼쪽 위 칸 하나로 `merged` 이고 `row_span`, `col_span` 에 차지하는 행과 열 수가 붙는다(DOCX, HWPX, XLSX, PPTX). XLSX 의 빈 병합 범위는 왼쪽 위 칸을 빈 글로 싣는다. DOCX, HWPX 의 표는 `anchor` 에 본문에서 그 앞에 오는 문단 수를 싣는다(HWPX 는 표를 품은 문단 바로 뒤, 다른 형식은 -1). `.hwp` 는 `format: hwp` 이고 `meta` 에 옮기지 못한 내용 수. PPTX 는 글 도형의 문단이 `s<슬라이드>sh<shape_id>p<k>`(그룹 안까지, style 은 도형 이름), 표는 슬라이드를 가로질러 `t<i>`(name 은 `슬라이드 <n>`, 병합에 덮인 칸은 뺌), 차트 글은 `s<슬라이드>c<shape_id>p<k>`(제목, `항목: ...`, 계열마다 `이름: 값, 값`, style chart), 노트는 `s<슬라이드>np<k>`(style notes), `meta.slides`. 차트와 노트 문단은 `editable` 이 거짓이라 읽기만 한다. PDF 는 쪽마다 빈 줄을 뺀 글 줄 `pg<쪽>p<k>`(`editable` 거짓)와 `fields`(AcroForm 필드 `f:<전체 이름>`, kind text/checkbox/choice/other, 값, 처음 나온 쪽), `meta.pages`. 다른 형식의 `fields` 는 빈 값 |
| `preview(document, plan)` | 바뀔 곳(before, after)과 문제(없는 대상, 같은 대상 두 번, 변화 없음, 항목 없음). 순수 함수 |
| `apply(path, plan, out_path)` | 계획을 적용해 `out_path` 에 저장하고 다시 읽은 구조. 원본은 두고, 같은 입력이면 같은 결과. DOCX 는 첫 run 에 글을 넣고 나머지 run 을 지워 글꼴과 굵기를 남기고, 셀 전체 치환은 첫 문단만 남긴다. XLSX 는 숫자였던 칸에 숫자 꼴 글이 오면 숫자로 둔다. HWPX 는 글이 있는 첫 run 에 넣어 그 run 의 글자 모양(charPrIDRef)을 남기고 글만 있는 나머지 run 을 지운다(구역 설정, 표가 든 run 은 남김). `save_to_path(mode="patch")` 로 손대지 않은 파트를 바이트 그대로 두고, 그럴 수 없으면 저장하지 않는다(HWP 에서 연 문서만 다시 묶는다). 결과 경로는 `.hwpx` 만 받는다. PPTX 는 DOCX 와 같은 run 규칙(도형 문단, 셀, 셀 안 문단). PDF 는 `ValueError`(본문은 고치지 않는다) |
| `verify_edit(before, after, plan)` | 대상마다 계획한 글이 들어갔는가, 계획 밖이 바뀌지 않았는가(셀과 그 안 문단은 한 묶음), id 가 사라지지 않았는가, `{{` 가 남지 않았는가 |
| `TemplateSchema`, `TemplateField` | 템플릿 id(한글, 영문, 숫자, `-`, `_` 64자까지), 형식(docx, xlsx, hwpx, hwp, pptx, pdf), 종류(placeholder, blank_form), 원본 sha256, 필드(이름, type: text, long_text, date, date_range, number, choice, required, max_chars, max_lines, options, locator). choice 는 options 중 하나만 받고, checkbox 자리의 필드는 choice 여야 하며 options 를 비우면 로케이터의 선택지를 쓴다. locator 는 `placeholder{token}`, `table_cell{table,row,col}`(DOCX, HWPX, PPTX), `anchor_text{after}`(DOCX, HWPX), `sheet_cell{sheet,cell}`(XLSX), `shape_text{slide,shape}`(PPTX 도형 글 전체), `shape_line{paragraph,label,tail,lines}`(PPTX 도형 문단 id 에서 콜론까지 적은 label 뒤. tail 은 값 뒤에 남길 단위 글, lines 는 바꿔 쓸 글이 이어진 문단 수), `form_field{name}`(PDF), `inline_slot{paragraph,label}`(DOCX, HWPX 문단 id 안 라벨 바로 뒤 첫 빈 괄호), `checkbox{paragraph,options}`(DOCX, HWPX 문단 id 안 `□ 선택지` 묶음), `checkbox_row{boxes:[{paragraph,option}]}`(DOCX, HWPX 표에서 칸마다 `□ 선택지` 가 하나씩인 줄, 2개에서 20개, choice), `date_slot{paragraph,index}`(DOCX, HWPX 문단 id 안 index 번째 `년 월 일`. date 나 date_range 이고 date_range 는 다음 자리까지 쓴다). options 는 300개까지 |
| `scan_placeholders(document)` | 문단과 셀 글의 `{{이름}}` 을 처음 나온 순서로 한 번씩. 이름은 한글 포함 단어 글자 |
| `schema_from_placeholders(id, document, hash, hints)` | 찾은 자리표시자마다 text 필드. hints 는 같은 이름 필드의 type 등을 덮는다. 자리표시자가 없거나 문서에 없는 hint 면 `ValueError` |
| `check_locators(schema, document)` | 필드마다 자리가 문서에 있는가(자리표시자, 표 칸 범위, 기준 글, 시트)와 형식에 맞는 로케이터인가. 문제 목록 |
| `validate_values(schema, values)` | 모르는 필드, 빠진 필수 필드, date(`YYYY-MM-DD`), date_range(`시작 ~ 끝`, 시작이 끝보다 늦지 않게), number(숫자나 쉼표 있는 숫자 글), max_chars, max_lines. 문제 목록 |
| `render_value(field, value)` | 문서에 들어갈 글. 숫자는 쉼표 없이, 기간은 `시작 ~ 끝` |
| `place_tokens(path, fields, out_path)` | 빈 양식의 자리마다 `{{이름}}` 을 넣은 사본을 저장하고 다시 읽은 구조. 값 검사를 건너뛰고 어댑터의 채우기를 바로 쓴다. checkbox, checkbox_row, date_slot, form_field, placeholder 자리는 `ValueError` |
| `fill(path, schema, values, out_path)` | 값 검사(문제가 있으면 `TemplateValueError`, 파일은 만들지 않음) 뒤 로케이터마다 넣어 저장하고 다시 읽은 구조. 원본은 두고 같은 값이면 같은 결과. DOCX 와 HWPX 자리표시자는 run 여럿에 걸쳐도 시작 run 의 서식으로 합치고 토큰 밖 run 은 그대로 둔다. table_cell 은 셀 전체 치환, anchor_text 는 기준 글 뒤에 글이 있으면 그 글을, 없으면 다음 문단을 바꾼다. XLSX sheet_cell 은 빈 칸에도 쓰고 number 필드는 숫자로, 칸 전체가 토큰 하나인 자리표시자도 숫자로 둔다. `=` 로 시작하는 값은 수식이 아닌 글로 저장한다. PPTX 는 자리표시자(도형과 표 칸), shape_text(첫 문단 첫 run 만 남겨 서식 유지), shape_line(라벨과 tail 은 두고 그 사이만 바꾸고, lines 가 둘 이상이면 뒤 문단은 비운다), table_cell. inline_slot 은 괄호 안쪽만 값으로 바꿔 괄호와 뒤 글, run 서식을 둔다. checkbox 는 고른 선택지 앞 칸을 `■`, 나머지 칸을 `□` 로 한 글자씩 바꾼다. checkbox_row 는 줄의 모든 칸에 같은 일을 한다. date_slot 은 `년 월 일` 글자를 두고 숫자 자리만 `2026년 3월 5일` 꼴로 바꾸며, 앞 공백(가운데나 오른쪽 배치)은 남기고 인쇄된 연도가 값과 다르면 값의 연도로 바꾼다. 다시 채우면 같은 자리를 고친다. PDF 는 form_field 만 쓰고 `NeedAppearances` 를 켜 보는 쪽이 외형을 다시 그리게 한다(pypdf 외형은 한글 글꼴이 없어 쓰지 않는다). 자리가 없으면 `KeyError` |
| `detect_fields(document)` | 빈 양식의 채울 자리 후보 `FieldCandidate[{name, label, type, required, options, locator, rule, confidence}]`. 순수 함수라 같은 문서면 같은 목록과 순서. 규칙은 본문 문단 `라벨:`(전각 `：` 포함) 뒤가 비었거나 밑줄(`_`, `＿`)만 있으면 anchor_text(뒤가 비면 다음 문단이 빈 줄일 때만, 같은 기준 글이 앞 문단에 있으면 뺀다), 표에서 라벨 칸의 병합 폭 바로 다음 열에서 시작하는 칸이 비면 table_cell(라벨이 20자 이하이고 문장이 아니면 high, 아니면 low), 오른쪽이 없거나 차 있고 행 병합 폭 바로 아래 칸이 비면 아래 칸(low), XLSX 는 글 라벨 칸의 병합 폭 바로 오른쪽 주소가 비었거나 빈 병합 범위의 왼쪽 위 칸이면 sheet_cell(숫자, 수식은 라벨로 보지 않고, 다른 병합 범위에 덮인 자리는 뺀다), DOCX, HWPX 의 본문과 표 칸 안 문단에서 `라벨(   )` 처럼 낱말 바로 뒤 빈 괄호(공백이나 밑줄 2자 이상)마다 inline_slot(같은 문단의 같은 라벨은 한 번), `□`, `☐` 칸 묶음마다 checkbox(type choice, options 는 칸 뒤 낱말, 끝의 괄호 자리는 뗌, 라벨은 첫 칸 앞 글이나 바로 왼쪽 칸 글, 둘 다 없으면 `선택` 이고 low, 선택지가 둘 이상이면 필수). `동의함 □   동의안함 □` 처럼 한 줄에서 칸이 이름 뒤에 오면(칸이 둘 이상, 칸마다 앞에 이름, 마지막 칸 뒤에 글 없음) 칸 앞의 글을 이름으로 본다. `□ 유의사항` 처럼 칸 기호를 글머리로 쓴 제목은 뺀다(칸 하나로 시작하고, 뒤에 본문이나 표가 이어지고, 앞뒤 문단이 다른 칸이 아니고, 동의나 해당을 묻는 글이 아닐 때. 표의 폭을 다 쓰는 칸에 하나뿐인 것도 제목이다). `□에 체크 표시하여 주시기 바랍니다` 처럼 칸 기호 바로 뒤에 조사나 `표시해` 가 붙어 칸을 가리켜 말한 안내 문장의 기호도 뺀다. PPTX 는 표 규칙과 글 도형의 `라벨: 자리` 인 줄(뒤가 비었거나, 빈 `년 월 일` 이거나, `OOO`, `홍길동` 같은 바꿔 쓸 글이거나, 뒤에 단위만 있으면 shape_line. `RFP 참고` 처럼 적는 법을 알리는 글이면 low), PDF 는 글, 선택, 체크박스 폼 필드마다 form_field(라벨은 전체 이름의 마지막 마디, high, 선택 필드, 선택지가 있으면 choice 와 options. 받는 값 이름이 없는 체크박스는 뺀다). 표에서 라벨 칸 오른쪽으로 `□ 선택지` 하나짜리 칸이 둘 이상 이어지면 checkbox_row 하나(라벨이 여러 행에 걸치면 그 행들을 합치고, 괄호를 뗀 이름이 겹치면 괄호까지 쓴다. 라벨에 중복, 복수, 모두가 있으면 하나만 고르는 choice 로 묶지 않고 칸마다 checkbox), 월이나 일이 빈 `년 월 일` 마다 date_slot(`~` 나 `부터` 로 이어진 둘은 date_range 하나, 라벨은 앞 글, 왼쪽 칸, 폭이 같은 열 머리 순이고 없으면 `날짜` 나 `기간` 이며 low). 칸 기호나 빈 날짜가 든 글은 표 라벨로 보지 않는다. `{{` 가 든 칸과 문단은 라벨도 빈 칸도 아니고, 같은 칸은 오른쪽 규칙이 먼저다. type 은 라벨 낱말로(기간 date_range, 일자/날짜/생년월일/일시 date, 금액/수량/비용/개수/액 number, 사유/내용/목적/비고/요청사항 long_text, 그 밖 text), name 은 라벨의 글자와 숫자만(비면 `field`, 겹치면 `_2`, `_3`). `to_field()` 로 `TemplateField`. 체크 칸의 라벨은 칸 앞의 글, 왼쪽 칸의 글, 선택지가 하나면 그 선택지, 그 밖에는 `선택` 순으로 정한다 |
| `suggest_template_id(path)` | 파일 이름(NFC 로 합친 뒤 허용 밖 글자는 `_`)에 `-v1`. 남는 글자가 없으면 `form-v1` |
| `verify_fill(after, schema, values)` | 값 검사, 필드의 `{{이름}}` 이 남지 않았는가, 채운 값이 제자리(셀, 시트 칸, 문단 안)에 있는가 |
| `render(path, "html" \| "pdf" \| "png", out_dir)` | html 은 어댑터(DOCX 는 mammoth, XLSX 와 HWPX 는 직접 만든 표와 문단. 본문 이스케이프), pdf 는 LibreOffice headless, png 는 pdftoppm. HWPX 와 HWP 는 LibreOffice 가 열지 못해 rhwp 가 쪽마다 SVG 를 만들고, `rsvg-convert` 가 있으면 그것이 fontconfig 글꼴로 pdf 와 쪽마다 png(`<이름>-<쪽>.png`, 110dpi)를 그린다(없으면 rhwp 가 직접 그린다. 200쪽 넘으면 거부). PDF 원본은 LibreOffice 없이 `out_dir` 에 사본을 두고 png 는 그 사본을 pdftoppm 으로. 폼에 한글 값이 있으면 그 필드에 시스템의 한글 글꼴(fc-match 가 찾은 `.ttf`)을 넣은 임시 사본으로 그린다(글꼴이 없으면 한글 값이 빠진다). 만든 파일 경로 목록. 프로그램이 없거나 실패하면 `RenderUnavailable` |
| `locate(path)` | 문단과 칸이 쪽 그림의 어디에 있는지 `SpotMap{pages, spots[{id, page, x, y, w, h}]}`(쪽 크기 대비 0에서 1). 자리마다 배경색을 다르게 칠한 임시 사본을 그려 색을 찾으므로 빈 칸도 나온다. 쪽을 넘는 문단과 칸은 쪽마다 하나씩. DOCX, XLSX, PPTX 는 LibreOffice PDF 를 pdftoppm 으로(antialias 없이), HWPX 는 rhwp SVG 의 사각형으로, PDF 는 폼 필드 위젯의 좌표를 읽는다. XLSX 는 쓰인 범위 안의 값 없는 칸도 준다. 앞 60쪽, 자리 10000개까지. `.hwp` 는 `UnsupportedFormat`. 원본은 그대로이고 같은 파일이면 같은 결과. HWPX 는 칠한 사본에 저장된 줄 배치(`linesegarray`)를 되살려 원본과 같은 자리에 그린다 |
| `spot_id_for(document, locator)` | 로케이터의 값이 들어갈 문단, 칸, 폼 필드의 id. 정할 수 없으면 빈 글 |
| `output_suffix(path)` | 결과 파일 확장자. 원본 그대로이고 `.hwp` 만 `.hwpx` |

**처리 흐름**: `parser_registry` 에서 확장자로 어댑터 고르기, 어댑터의 `inspect` / `replace` / `fill` / `to_html`(채우기는 `template_schema` 의 값 검사와 로케이터별 값 만들기를 먼저 한다), `render_service` 의 LibreOffice 와 poppler 호출(한 번에 하나, 프로필 디렉터리 분리), HWP 계열은 `rhwp_renderer`(한 번에 하나), `verify_service` 대조 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `packages/docparse/pyproject.toml` | docparse | 패키지 정의와 의존(python-docx, openpyxl, python-pptx, mammoth, pypdf, python-hwpx 6.12.0, rhwp-python 0.8.1) |
| `packages/docparse/src/docparse/__init__.py` | api | 공개 API |
| `packages/docparse/src/docparse/document_model.py` | schema | IR(Document, Table, Cell, Paragraph, Run)과 id 규칙 |
| `packages/docparse/src/docparse/edit_plan.py` | schema | 편집 계획, 미리보기(순수) |
| `packages/docparse/src/docparse/parser_protocol.py` | schema | `FormatAdapter` 계약 |
| `packages/docparse/src/docparse/parser_registry.py` | service | 확장자로 어댑터 선택, `inspect`, `apply`, `to_html`, `render`, `output_suffix` |
| `packages/docparse/src/docparse/adapters/docx_adapter.py` | service | DOCX(python-docx, mammoth) |
| `packages/docparse/src/docparse/adapters/xlsx_adapter.py` | service | XLSX(openpyxl) |
| `packages/docparse/src/docparse/adapters/hwpx_adapter.py` | service | HWPX 와 HWP 읽기(python-hwpx), 쓰기는 HWPX |
| `packages/docparse/src/docparse/adapters/pptx_adapter.py` | service | PPTX(python-pptx) 도형 글과 표 |
| `packages/docparse/src/docparse/adapters/pdf_adapter.py` | service | PDF(pypdf) 글 줄 읽기와 AcroForm 폼 필드 채우기 |
| `packages/docparse/src/docparse/render/render_service.py` | client | LibreOffice, pdftoppm 호출과 쪽 수 |
| `packages/docparse/src/docparse/render/form_font_service.py` | service | 그릴 PDF 사본의 한글 값 필드에 시스템 한글 글꼴 넣기 |
| `packages/docparse/src/docparse/render/rhwp_renderer.py` | client | rhwp 로 HWPX, HWP 의 SVG 를 만들고 rsvg-convert(없으면 rhwp)로 PDF, PNG |
| `packages/docparse/src/docparse/render/spot_finder.py` | service | 자리마다 색 배정, 그림과 SVG 에서 색 찾기, 쪽 안 좌표와 로케이터의 자리 id(순수) |
| `packages/docparse/src/docparse/verify/verify_service.py` | service | 편집과 채우기 결과 검증(순수) |
| `packages/docparse/src/docparse/template/template_schema.py` | schema | 템플릿 스키마, 로케이터, 자리표시자 찾기, 값 검사와 글 만들기(순수) |
| `packages/docparse/src/docparse/template/field_detect.py` | service | 빈 양식 필드 후보 탐지와 템플릿 id 제안(순수) |
| `packages/docparse/src/docparse/template/slot_text.py` | schema | 문단 글 안의 빈 괄호 자리와 체크 칸 위치(순수) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `packages/docparse/tests/test_docx_adapter.py`(빈 괄호와 체크 칸 탐지, 채우기, 검증) |
| 단위 | `packages/docparse/tests/test_xlsx_adapter.py` |
| 단위 | `packages/docparse/tests/test_hwpx_adapter.py`(HWPX 왕복, run 서식, 병합, HWP 읽기) |
| 단위 | `packages/docparse/tests/test_pptx_adapter.py`(도형과 표 id, run 서식, 채우기 셋, 로케이터 검사, 노트와 차트 읽기 전용, 병합 폭) |
| 단위 | `packages/docparse/tests/test_pdf_adapter.py`(글 줄과 폼 필드, 폼 채우기와 검증, 본문 고치기 거부, 탐지, 렌더 사본) |
| 단위 | `packages/docparse/tests/test_edit_plan.py`(바뀔 곳, 문제, 읽기 전용 거절) |
| 단위 | `packages/docparse/tests/test_verify_service.py` |
| 단위 | `packages/docparse/tests/test_render_service.py` |
| 단위 | `packages/docparse/tests/test_form_font_service.py`(한글 값 필드만 글꼴 교체, 바꿀 것이 없을 때, 글꼴이 없을 때) |
| 단위 | `packages/docparse/tests/test_spot_finder.py`(색 배정, 그림과 SVG 의 상자, 칸과 안쪽 문단 합치기, 형식마다 모든 id 찾기, 칠해도 글 그대로, HWP 거절, 로케이터의 자리) |
| 단위 | `packages/docparse/tests/test_template_schema.py`(choice 와 checkbox 선택지, 잘못된 로케이터 모양) |
| 단위 | `packages/docparse/tests/test_slot_text.py`(괄호 안쪽 범위, 라벨, 선택지, 칸 위치, 날짜 자리 채우기와 다시 채우기) |
| 단위 | `packages/docparse/tests/test_row_date_fill.py`(체크 줄과 날짜 자리의 탐지, 채우기, 검증을 DOCX 와 HWPX 로, 없는 자리와 잘못된 로케이터 모양) |
| 단위 | `packages/docparse/tests/test_field_detect.py`(규칙마다 정상과 경계, 병합 칸 중복 없음, 병합 폭 따라 오른쪽과 아래 칸, XLSX 빈 병합 범위와 덮인 자리, PDF 체크박스 choice, 칸 기호 글은 라벨 아님, 형식과 이름 추측, 템플릿 id, 체크 줄 묶기와 여러 개 고르는 줄, 날짜와 기간, 선택지 59개) |

**제약과 미구현**: PPTX 는 마스터와 레이아웃의 글을 읽지 않고(`# ponytail`), 노트와 차트 글은 읽기만 한다. 편집 계획이 읽기 전용 문단을 가리키면 `고칠 수 없는 대상(읽기 전용)` 문제로 막는다. PDF 는 본문을 고치지 않고 폼 필드만 채우며, 서명 필드와 값 없는 상위 노드는 kind other 로 싣는다(`# ponytail`). 채운 PDF 의 외형은 보는 프로그램이 다시 그린다(`NeedAppearances`). 한글을 그리지 못하는 프로그램에서는 값이 안 보일 수 있다. 쓰기 도구의 PDF 미리보기는 PDF 그대로 HUD 의 PDF 뷰어로 보낸다. 테스트의 PDF 는 pypdf 로 만든 작은 폼이고 실제 양식은 미국 W-9(필드 23개)와 I-9(128개)로 채우기와 HUD 의 Chrome PDF 뷰어 표시를 확인했다(2026-12-25). 뷰어와 ash-mcp 컨테이너의 PNG(2026-12-26) 모두 한글과 영문, 체크가 보인다. PPTX 는 빈 제목 틀처럼 라벨이 없는 도형을 후보로 내지 않는다. `detect_fields` 는 규칙 기반이고, 그림으로 보는 검토는 HUD 의 양식 등록 창이 한다. `locate` 는 HWPX 의 칸 안 문단(rhwp 가 문단 배경을 그리지 않는다), PPTX 의 문단 여럿인 도형 속 빈 문단, 돌려 놓은 PDF 쪽(`# ponytail`), XLSX 의 쓰인 범위 밖 칸을 찾지 못하고, 문서에 배정한 색과 똑같은 색이 있으면 자리가 넓어진다(`# ponytail`). HWPX 는 칠한 사본의 줄이 원본과 몇 px 다를 수 있다. 빈 괄호는 바로 앞 낱말이 라벨이라 `(   )` 앞에 낱말이 없거나 숫자뿐이면 못 찾고, 체크 칸은 한 문단 안의 칸만 한 묶음으로 본다. 후보는 사용자가 확인하는 초안이다. HWPX 는 본문 문단에 바로 든 표만 읽고(셀 안 표, 글상자, 머리글, 바닥글, 각주는 보지 않음, `# ponytail`), HWP 는 python-hwpx 가 HWPX 모델로 바꿔 열어 옮기지 못한 내용이 결과에서 빠질 수 있다(`meta.unconverted`). rhwp 파싱은 프로세스 안이라 시간 제한이 없다(`# ponytail`). 리눅스에서 rhwp 가 직접 그리면 글꼴을 정확한 이름으로만 찾아 한글이 빠지고, rhwp 휠의 FreeType 에 `FT_Palette_Select` 가 없어 import 가 실패한다. ash-mcp 이미지는 휠의 FreeType 을 시스템 것으로 교체하고 `librsvg2-bin` 을 깐다(`mcp/Dockerfile`). 테스트의 HWPX, HWP 는 python-hwpx 로 만든 것이고 한/글로 만든 실제 공고 양식은 아직 확인하지 않았다. DOCX 의 중첩 표는 읽지 않고, 하이퍼링크 안의 run 은 치환하지 않는다(`# ponytail`). 채우기는 DOCX 머리글, 바닥글, 중첩 표, 하이퍼링크 안을 보지 않고(`# ponytail`), 그림이 든 run 에 토큰이 있으면 그 run 의 그림이 사라진다. XLSX 자리표시자는 수식 칸 안에서 바꾸지 않는다. anchor_text 는 본문 문단을 먼저, 그다음 표 칸마다 그 칸의 문단 안에서 처음 나온 기준 글만 쓴다. XLSX 는 openpyxl 이 차트와 그림을 저장하지 않는다(`# ponytail`). 테스트는 코드로 만든 작은 파일로 왕복하고, LibreOffice 렌더는 프로그램이 없는 경우만 검사한다(실제 렌더는 ash-mcp 컨테이너에서 수동 확인). rhwp 렌더는 테스트에서 실제로 PDF, PNG 를 만든다.

---

### docs_mcp: 행정문서 MCP 서버

**설명**: 에이전트가 문서 폴더(`ASH_DOCS_DIR`, 기본 `~/Documents/ash`)의 행정문서를 docs MCP 서버의 도구로 읽고 고친다. 서버(`packages/docs_mcp`)는 `ash-mcp` 컨테이너에서 `docparse` 만 불러 돌고, 문서 폴더 밖 경로는 거부하며, 결과는 원본 옆 `<이름>.edited-<시각>.<확장자>` 로 저장해 원본을 덮어쓰지 않는다. 수정은 `plan_edit`(미리보기) 과 `apply_edit`(적용) 둘로 나뉘어 사용자가 바뀔 곳을 본 뒤 적용하고, `apply_edit` 는 MCP 정책의 쓰기 도구(ask)라 승인 모달을 거친다. 자주 쓰는 양식은 템플릿으로 등록해(`<문서 폴더>/.templates/<id>/` 에 스키마와 원본 사본) 값만 받아 `<이름>.filled-<시각>.<확장자>` 로 채운다. `register_template`, `fill_template` 도 쓰기 도구(ask)다. `create_document` 는 내용 명세로 새 DOCX, PPTX, XLSX 를 문서 폴더 안에 만들고, 역시 쓰기 도구(ask)다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `list_documents(subdir)` | 폴더 안 DOCX, XLSX, HWPX, HWP, PPTX, PDF 목록(상대 경로, 크기, 수정 시각). 숨김 폴더(`.render`)는 뺀다 |
| `inspect_document(path, include_empty, table, offset, limit)` | id 가 붙은 문단과 표 셀. 빈 문단은 기본으로 뺀다. 항목이 2000개를 넘으면 들어가는 표까지 싣고 나머지 표는 `tables_omitted[{id, name, rows, cols, cells_total}]` 와 `truncated` 로 알린다. `table`(표 id 나 시트 이름)을 주면 그 표의 셀만 `offset` 부터 `limit`(최대 2000)개, 더 있으면 `next_offset`. 없는 표는 `error`. PDF 는 `fields[{id, name, kind, value, page}]` 가 붙는다(폼 필드가 없는 문서는 키 없음). 읽기 전용 문단(PDF 글 줄, PPTX 노트와 차트)에는 `readonly: true`, 병합 칸에는 1보다 큰 `row_span`, `col_span` 이 붙는다. DOCX, HWPX 의 표에는 본문에서 그 앞에 오는 문단 수 `anchor` 가, 문단이 둘 이상인 칸에는 문단마다 고칠 `paragraphs[{id, text}]` 가 붙는다 |
| `plan_edit(path, replacements[{target, text}])` | `plan_id`, 바뀔 곳, 문제. 같은 원본 상태와 같은 계획이면 같은 `plan_id` |
| `apply_edit(plan_id)` | 새 파일 경로와 검증 결과(`.hwp` 원본의 결과는 `.hwpx`). 문제가 있는 계획, 모르는 id, 계획 뒤 바뀐 원본은 `error`. 같은 `plan_id` 를 다시 부르면 처음 결과를 그대로 돌려준다 |
| `render_document(path, html \| pdf \| png)` | html 은 본문 문자열, pdf 와 png 는 `.render/<이름>/` 아래 파일 경로. 백엔드가 png, pdf 결과를 문서 첨부(`kind: document`, `store: docs`, `pages`)로 만들어 HUD 문서 창에 띄운다 |
| `locate_spots(path)` | HUD 문서 창이 쓴다. `{path, spots, preview, reason?}`. 쪽 PNG(`preview`)와 그 위의 자리(`docparse.locate`). 그림과 자리의 쪽 수가 다르거나 `.hwp` 면 `spots` 를 비우고 `reason` 에 이유. 원본의 크기와 수정 시각이 같으면 앞 결과를 그대로 준다(최근 16개, 프로세스 메모리) |
| 사용자 "그 신청서 채워줘"(채우기 뒤) | fill_template, apply_edit, create_document 결과의 `preview`(저장한 파일의 png, PDF 원본은 pdf 렌더)가 HUD 문서 창에 바로 뜬다. 렌더가 실패해도 저장은 성공이고 `preview.error` 만 실린다 |
| `list_templates()` | 등록된 템플릿마다 `template_id`, `format`, `kind`, `source`(등록한 원본의 상대 경로), `fields`(개수) |
| `get_template_schema(template_id)` | 위 요약과 `fields[{name, type, required, max_chars, max_lines}]`. 로케이터는 싣지 않는다. 모르는 id 는 `error` |
| `register_template(path, template_id, kind, fields)` | placeholder 는 `{{이름}}` 을 찾아 필드로(fields 는 type 등 덮기), blank_form 은 fields 에 locator 필수(choice 는 options 도). 자리가 문서에 없으면 `error` 와 `issues`, 등록하지 않음. 결과는 요약, `registered`, `fields`. 같은 id 와 같은 원본을 다시 부르면 `registered: false` 로 있던 것을 돌려주고, 같은 id 에 원본이 다르면 새 버전 id 를 요구하는 `error` |
| `detect_fields(path)` | `{path, template_id: 제안 id, format, candidates[{name, label, type, required, locator, rule, confidence, spot, spots}]}`(`spot` 은 값이 들어갈 자리의 id, `spots` 는 그 자리 전부. checkbox_row 는 칸마다 하나). 아무것도 저장하지 않고 같은 파일이면 같은 결과. 후보의 name, type, required, locator 는 그대로 `register_template(kind=blank_form)` 의 fields 가 된다. 200개를 넘으면 앞 200개와 `truncated`. 경로 검사와 20MB 제한은 다른 도구와 같고 오류는 `error` |
| `make_placeholder_copy(path, fields)` | 빈 양식 옆에 `<이름>.template.<확장자>`(HWP 는 .hwpx) 사본을 만들고 fields 의 자리마다 `{{필드 이름}}` 을 넣어 `{source, path, placeholders, created, next, preview}`. 자리는 table_cell, anchor_text, sheet_cell, shape_text, inline_slot 만(checkbox, checkbox_row, date_slot, form_field 는 `error`). 자리가 문서에 없으면 `error` 와 `issues`. 같은 자리표시자를 가진 사본이 이미 있으면 다시 만들지 않고 `created: false`, 다른 사본이면 덮어쓰지 않고 `error`. 쓰기 도구(readOnlyHint 거짓) |
| `fill_template(template_id, values)` | 값 검사에 걸리면 `error` 와 `issues`(파일 없음). 통과하면 원본 자리 옆 `<이름>.filled-<시각>.<확장자>` 에 저장하고 `{template_id, fill_id, path, verify{ok, issues}, preview}`. 검증이 실패해도 파일은 남기고 이유를 싣는다. 같은 템플릿과 같은 값이면 같은 `fill_id` 라 다시 불러도 처음 결과를 그대로 돌려주고 파일을 더 만들지 않는다. 같은 초에 다른 값으로 채워 이름이 겹치면 `-<fill_id>` 를 붙인다 |
| `create_document(path, title, blocks, slides, sheets)` | 확장자로 형식을 정해 DOCX 는 `title`, `blocks[{type: heading \| paragraph \| bullets \| table, text, level, items, rows}]`, PPTX 는 `slides[{title, subtitle, bullets, table, notes}]`, XLSX 는 `sheets[{name, rows}]` 로 새 파일을 만들고 `{path, format, paragraphs, tables, slides, preview}`. 확장자와 칸이 맞지 않거나 빈 슬라이드, 겹치는 시트 이름이면 `error`(파일 없음). 이미 있는 파일은 덮어쓰지 않고 `error`. 같은 경로와 같은 내용으로 다시 부르면 처음 결과를 그대로 돌려준다(프로세스 메모리) |
| 사용자 "발표 자료 PPTX 만들어줘" | 문서 에이전트가 구성을 보여 확인받고 create_document(승인)로 문서 폴더에 만들면 결과의 `preview` 가 HUD 문서 창에 뜬다 |
| 사용자 "출장신청서 써줘. 12월 3일부터 5일까지" | 에이전트가 list_templates, get_template_schema 로 필드를 보고 빠진 필수 값을 묻고, 다 모이면 fill_template(승인) 결과의 경로와 검증을 전한다 |
| 사용자 "이 빈 양식 등록해줘" | 에이전트가 detect_fields 를 불러 화면에 양식 등록 창(`kind: form` 첨부)이 열리고 후보를 한 줄씩(이름, 라벨, 형식, 위치) 보인다. 창에서 고쳐 직접 등록하거나, 사용자가 빼거나 고쳐 확정한 목록으로만 register_template(blank_form, 승인) |
| 사용자 "출장신청서 기간을 12월 3일에서 5일로 바꿔" | 에이전트가 inspect 로 id 를 고르고 plan_edit 결과를 "대상 id: 전 → 후" 로 보인 뒤, 사용자가 맞다고 하면 apply_edit |

**처리 흐름**: `DocsPaths` 경로 검사, `docparse.inspect`, `preview` 로 `PlanStore` 에 계획 보관, 승인 뒤 `docparse.apply` 와 `verify_edit`, 결과 보관 순. 템플릿은 등록 때 `inspect`, 스키마 만들기, `check_locators`, `TemplateStore` 에 원본 사본과 `schema.json` 쓰기, 채울 때 `validate_values`, `fill_id` 로 기록 찾기, 없으면 원본 사본에 `docparse.fill`, `verify_fill`, `fills/<fill_id>.json` 쓰기 순. 파일은 임시 파일에 쓴 뒤 이름을 바꾼다. 20MB 넘는 파일은 열지 않는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `packages/docs_mcp/src/docs_mcp/docs_server.py` | api | MCPServer 와 도구 열세 개(`DocsService`), 주석(readOnlyHint) |
| `packages/docparse/src/docparse/create/document_builder.py` | service | 내용 명세(`DocumentSpec`)로 새 DOCX, PPTX, XLSX 쓰기(숨김 임시 파일에 쓴 뒤 이름 바꾸기, 있는 파일 거절) |
| `packages/docs_mcp/src/docs_mcp/docs_paths.py` | common | 문서 폴더 안 경로 검사(숨김 이름 거부), 결과, 렌더, 템플릿 자리, 목록 |
| `packages/docs_mcp/src/docs_mcp/plan_store.py` | repository | 편집 계획 보관(원본 크기와 수정 시각으로 id) |
| `packages/docs_mcp/src/docs_mcp/template_store.py` | repository | 템플릿 스키마, 원본 사본, 채우기 기록을 `.templates/` 에 파일로(원본 sha256, `fill_id`) |
| `mcp/servers.yaml`, `mcp/Dockerfile` | mcp(컨테이너) | `docs` 항목(포트 8001), LibreOffice, poppler, 나눔 글꼴, workspace 설치 |
| `docker-compose.yml` | infra | `ASH_DOCS_DIR` 를 ash-mcp 의 `/data/documents` 로, 백엔드에는 같은 폴더를 읽기 전용으로, 백엔드 `ASH_MCP_SERVERS` 에 docs |
| `src/ash_industry/core/tools/mcp_loader.py` | core | 도구 주석을 와이어 이름(readOnlyHint)으로 넘긴다(mcp 2.x 모델은 snake_case). 서버별 첨부 규칙 `ARTIFACT_RULES`(media, docs) |
| `src/ash_industry/core/tools/tool_artifacts.py` | core | `document_artifacts`: render_document 의 png, pdf 결과나 쓰기 도구의 `preview` 를 문서 첨부 하나로(`.render/` 아래 파일만, 60쪽까지, 순수) |
| `src/ash_industry/ui/web/router/docs_router.py` | ui | `GET /api/docs/files/{path}`: 문서 폴더(`ASH_DOCS__DIR`) `.render/` 아래 png, pdf 만 |
| `src/ash_industry/ui/web/static/app/media.js` | ui | 결과물 모달의 문서 보기(쪽 넘김, PDF 뷰어). 띄우고 닫을 때 `media:document` 이벤트로 원본 경로를 알린다 |
| `src/ash_industry/app/docs_bridge.py` | service | HUD 가 에이전트 없이 docs MCP 도구를 부를 때 정책 판정(에이전트 이름 `hud`, ask 는 버튼 누름을 승인으로 보고 deny 만 막음), 호출(서버 시간 제한), 결과 기록, 결과 글을 dict 와 문서 첨부로 |
| `src/ash_industry/ui/web/router/doc_edit_router.py` | ui | `GET /api/docs/structure`, `GET /api/docs/spots`, `POST /api/docs/plan`, `POST /api/docs/apply`, `GET /api/docs/fields`, `POST /api/docs/templates`(입력은 pydantic 으로 먼저 검사) |
| `src/ash_industry/ui/web/static/app/doc-edit.js` | ui | 문서 창의 `편집`(쪽 그림의 자리를 눌러 고치기, 흰 종이 위에서 문단과 칸을 바로 고치는 에디터, 저장 한 번으로 미리보기와 적용) |
| `src/ash_industry/ui/web/static/app/doc-spots.js` | ui | 쪽 그림 위에 자리를 얹는 층(고치기, 양식 검토)과 그 자리의 입력 칸 |
| `src/ash_industry/ui/web/static/app/form-register.js` | ui | 양식 등록 창. `detect_fields` 결과로 열려 필드 후보를 쪽 그림에 표시하고 고쳐 등록 |
| `src/ash_industry/ui/web/static/app/doc-ui.js` | ui | 편집 보기와 양식 등록 창이 같이 쓰는 요소 만들기와 REST 호출 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `packages/docs_mcp/tests/test_docs_paths.py` |
| 단위 | `packages/docs_mcp/tests/test_docs_server.py`(detect_fields 에서 등록과 채우기까지 DOCX, XLSX 와 HWPX 탐지, PPTX 와 PDF 목록, 폼 필드 채우기, 자리 결과 재사용과 쪽 수 불일치, 칸 안 문단 하나만 고치기) |
| 단위 | `tests/unit/test_doc_edit_docs_bridge.py`(hud 기록과 문서 첨부, 정책 deny 는 부르지 않음, 서버 없음, 시간 초과, 실패 기록, 결과 글 해석) |
| 통합 | `tests/integ/test_doc_edit.py`(구조, 나눠 읽기, 미리보기, 적용 뒤 문서 첨부, 쪽 그림과 자리, 필드 후보, 등록 오류 422, 잘못된 입력은 부르기 전에 422, 서버 없으면 503) |
| 단위 | `tests/unit/test_tools_tool_artifacts.py`(문서 첨부), `tests/unit/test_docs_docs_router.py`(렌더 파일만, 경로 탈출 404), `tests/unit/test_mcp_mcp_loader.py`(docs 서버 첨부) |
| 단위 | `packages/docs_mcp/tests/test_template_store.py` |
| 단위 | `packages/docparse/tests/test_document_builder.py`(형식별 만들고 다시 읽기, 맞지 않는 내용과 있는 파일 거절), `packages/docs_mcp/tests/test_docs_server.py`(create_document 한 번만 만들기, 경로 거절) |
| 단위 | `tests/unit/test_mcp_mcp_loader.py`, `tests/unit/test_policy_mcp_policy.py`(주석 이름) |

**보안**: 경로는 문서 폴더 안만(`..`, 절대 경로, `~`, `.` 으로 시작하는 이름 거부. `.templates`, `.render` 는 도구 경로로 열 수 없다). 템플릿 id 는 패턴(한글, 영문, 숫자, `-`, `_`)만 받아 폴더 밖을 가리키지 못한다. 채우는 값은 XLSX 에서 수식이 되지 않게 글로 저장한다. 문서 본문은 데이터이고 에이전트 지시문이 본문 속 지시를 따르지 않게 한다. 어느 에이전트가 docs 도구를 쓰는지는 MCP 정책 `agents.<id>.servers` 로 가른다(로컬 정책 파일). 호출 기록에는 인자가 60자까지 남으므로 개인정보가 든 긴 값은 잘린다.

**제약과 미구현**: 편집 계획은 서버 메모리에만 있어 ash-mcp 가 다시 뜨면 `plan_edit` 부터 다시 한다(`# ponytail`). HUD 에 파일 올리기와 미리보기 화면이 없어 파일은 문서 폴더에 직접 두고 결과도 거기서 연다. 렌더 PNG 는 경로만 돌려주고 에이전트가 그림을 보지는 않는다. 템플릿을 지우거나 고치는 도구는 없다(원본이 바뀌면 새 버전 id 로 등록). 채운 결과 파일을 지워도 같은 값으로 다시 부르면 기록만 돌려준다. PPTX, PDF 는 다음 단계다. 빈 양식 필드 탐지의 범위 밖은 docparse 절의 제약과 같다.

---

### effector: 도구 실행 사이드카

**설명**: `bash`, `read_file`, `write_file`, `edit_file`, `list_dir`, `glob`, `grep` 를 백엔드 프로세스가 아니라 별도 컨테이너 `ash-effector` 가 돌린다. effector 는 `.env` 를 받지 않고 검증키 하나만 받으며 `/root/.ash`(승인 규칙, auto mode, 결정 기록, 예산 원장)를 마운트하지 않는다. 모델이 시킨 셸이 백엔드의 모델 키, 접근 키, DSN 을 읽거나 승인 파일을 고칠 길이 없다. 백엔드는 sandbox 판정이 allow 로 끝난 직후 인자를 복사해 고정하고 canonical JSON 의 sha256 으로 지문을 만들어 capability token(`tool`, `digest`, `call_id`, `agent`, `exp`)에 Ed25519 로 서명한다. effector 는 받은 인자로 지문을 다시 만들어 token 과 맞추고, 서명, 도구 이름, 지문, 만료, 같은 `call_id` 재사용 가운데 하나라도 어긋나면 돌리지 않는다. 승인 화면이 본 인자와 실제로 도는 인자가 같다는 것을 코드가 아니라 서명이 보장한다. `web_fetch`, `web_search`(Brave 키가 필요하다), MCP, 사용자 도구는 그대로 백엔드다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `python -m ash_industry.effector keygen` | `ASH_EFFECTOR__SIGNING_KEY`(백엔드), `ASH_EFFECTOR__VERIFY_KEY`(effector) 한 쌍과 `ASH_EFFECTOR__ACCESS_KEY`(둘 다. 선택) |
| `ASH_EFFECTOR__URL`(compose 기본 `http://ash-effector:7790`) | 기동 때 `GET /tools` 로 스키마를 받아 같은 이름의 원격 도구를 등록한다. `ASH_EFFECTOR__ACCESS_KEY` 가 있으면 요청마다 `Authorization: Bearer` 로 싣고 effector 는 같은 값이 없는 요청을 401 로 막는다(`keygen` 이 세 값을 함께 찍는다). url 이 있는데 서명키가 없으면 기동하지 않는다. effector 가 안 떠 있으면 compose 의 `depends_on` 이 기다린다 |
| url 없음(로컬 실행, 테스트) | 같은 일곱 도구를 백엔드 안에서 돌리되 `BoundTool` 이 같은 검증을 한다. 서명키가 없으면 기동 때 만든 임시 키 |
| 승인(allow, always, auto, 승인 불필요)된 호출 | `ToolContext.capability` 에 token 을 실어 `POST /run {call_id, tool, params, capability}`. 결과는 `ToolResultMessage` 그대로 |
| token 이 어긋남 | `403 {error}`. 백엔드는 "실행하지 않음: <이유>" 오류 결과를 모델에 준다. 결정 기록의 지문과 대조할 수 있다 |
| 턴 취소(signal) | `DELETE /run/{call_id}`. bash 는 새 세션으로 띄워 셸과 자식을 프로세스 그룹째 죽인다(시간 초과도 같다). timeout 상한 600초 |
| effector 불통 | "effector 에 닿지 않아 실행하지 못함" 오류 결과. 도구를 백엔드 안에서 대신 돌리지 않는다 |
| 스케줄 작업, 목표 차례, 자율 행동 | 같은 길. 스케줄은 실행마다 새 `call_id` 를 만든다(같은 id 는 재사용으로 거부된다). token 에는 run 종류(`run_kind`: 대화는 `act`, 작업은 정의의 `run_kind`, 성찰의 자율 행동은 `notify`)가 실리고 `notify` token 으로는 `bash`, `write_file`, `edit_file` 을 돌리지 않는다(`core/policy/run_rules.py`) |

**처리 흐름**: 세션 실행기(`session._make_tool_executor`)와 스케줄러(`_call_tool`), 자율 행동(`_execute_autonomous`)이 인자를 `deepcopy` 로 고정하고 `sandbox.decide` 를 거친 뒤 `CapabilityIssuer.issue` 로 token 을 만들어 `ToolContext` 에 싣는다. `RemoteTool`(effector 모드) 또는 `BoundTool`(로컬 모드)이 `CapabilityVerifier.verify` 로 검사하고 안의 도구를 돌린다. effector 는 `EffectorService` 가 같은 검증기와 `ReplayGuard` 로 거른 뒤 제 `ToolRegistry` 에서 돌린다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/policy/capability.py` | core | 순수 규칙: `canonical_digest`, `CapabilityToken`(`run_kind` 포함), `CapabilityIssuer`(서명), `CapabilityVerifier`(검증. notify token 의 쓰기 도구 거부), `ReplayGuard`, `generate_keys` |
| `src/ash_industry/core/policy/run_rules.py` | core | 순수 규칙: run 종류(`notify`, `act`), notify run 이 못 보는 도구(`NOTIFY_EXCLUDED` 와 MCP write, unknown), `notify_registry` |
| `src/ash_industry/core/tools/bound_tool.py` | core | 로컬 모드의 래퍼. token 이 맞을 때만 안의 도구 실행 |
| `src/ash_industry/core/tools/tools_registry.py` | core | `ToolContext.capability` |
| `src/ash_industry/core/tools/builtin/bash.py` | core | 새 세션으로 띄워 그룹째 죽임, signal 취소, timeout 상한 |
| `src/ash_industry/effector/effector_server.py` | effector | FastAPI `GET /health`, `GET /tools`, `POST /run`, `DELETE /run/{call_id}` 와 `EffectorService` |
| `src/ash_industry/effector/effector_client.py` | effector | 백엔드 쪽 `EffectorClient`, `RemoteTool`, `remote_tools` |
| `src/ash_industry/effector/effector_cli.py` | effector | `serve`, `keygen`, effector 가 맡는 도구 일곱의 레지스트리 |
| `src/ash_industry/effector/effector_config.py` | effector | `ASH_EFFECTOR__VERIFY_KEY`, host, port |
| `src/ash_industry/ash_config.py` | ash_config | `EffectorConfig`(url, signing_key, token_ttl_sec, timeout_sec) |
| `src/ash_industry/app/infra_builder.py` | app | `build_capability`, `build_tool_registry`(원격 또는 묶인 로컬), 스케줄러와 `AppServices` 에 발급기 |
| `src/ash_industry/core/session.py`, `core/scheduler/scheduler_service.py` | core | 인자 고정과 token 발급 |
| `docker-compose.yml` | infra | `ash-effector` 서비스(env_file 없음, 검증키만, 작업 디렉터리만 마운트) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_policy_capability.py` |
| 단위 | `tests/unit/test_policy_run_rules.py` |
| 단위 | `tests/unit/test_tools_bound_tool.py` |
| 단위 | `tests/unit/test_effector_effector_server.py` |
| 단위 | `tests/unit/test_effector_effector_client.py` |
| 단위 | `tests/unit/test_tools_bash.py`(취소와 그룹 종료) |
| 통합 | `tests/integ/test_effector.py`(승인을 기다리는 사이 바뀐 인자는 돌지 않음, 서명 없는 세션은 거부, notify 세션의 쓰기는 effector 가 거부) |

**멱등**: 같은 token 은 한 번만 돈다(`ReplayGuard`, ttl 300초. effector 는 쓴 id 를 `ASH_EFFECTOR__STATE_DIR`(compose 볼륨 `effector_state`)의 `replay.jsonl` 에 적어 재시작해도 ttl 안의 token 을 다시 받지 않는다. 뜰 때 만료된 줄은 지운다). 같은 호출을 다시 돌리려면 새 승인과 새 token 이 필요하다. `keygen` 을 다시 돌리면 다른 쌍이 나오므로 둘을 함께 바꾼다.

**제약과 미구현**: effector 는 백엔드와 같은 이미지라 셸이 보는 파일은 같은 작업 디렉터리(`./src`, creative, docs, uploads, profile)다. 컨테이너 안 환경변수에는 검증키뿐이지만 그 키로는 token 을 만들 수 없다. 승인 화면은 지금처럼 `command` 와 `path` 만 보이고 `content`, `timeout` 은 보이지 않는다. effector 의 HTTP 인증은 `ACCESS_KEY` 를 비우면 없다(compose 네트워크 안, token 이 곧 권한). stdio MCP 와 사용자 `.py` 도구는 백엔드 안에서 돈다.

---

### extension: 확장

**설명**: 에이전트 전용 도구와 슬래시 명령을 플랫폼 밖 패키지로 둔다. `ASH_PLUGIN__EXTENSIONS_DIR`(기본 `~/.ash/extensions`, Docker 는 프로필 디렉터리의 `extensions/`) 아래 `<이름>/__init__.py` 마다 `register(ctx)` 를 이름순으로 부른다. 확장이 등록한 도구는 에이전트 전용 풀(`AppContext.agent_tools`)에 들어가 팀 정의의 `tools` 에 이름을 적은 에이전트만 쓰고 main 의 레지스트리에는 없다. 명령은 디스패처를 만든 뒤 에이전트 범위 명령으로 붙는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `register(ctx)` 의 `ctx.agent_tools.register(tool)` | 에이전트 전용 도구 하나 |
| `ctx.add_command(name, handler, description)` | `/<name>` 명령. handler 는 `(args, scope) -> str` |
| `ctx.memory`, `ctx.loops` | 사용자 기억과 약속 저장소. 없으면 None 이고 확장이 그 도구를 빼면 된다 |
| `ctx.mcp_audit` | MCP 도구 호출 기록(`McpAudit.recent`). 읽기만 한다. MCP 서버가 없으면 None |
| 확장 하나가 import 나 `register` 에서 실패 | 경고 로그 `extension_failed` 만 남기고 다음 확장을 읽는다. 기동은 막지 않는다 |
| 디렉터리가 없음 | 아무것도 읽지 않는다 |

**처리 흐름**: `InfraBuilder.build_agent_tools` 가 `ExtensionLoader.load` 로 패키지를 `ash_ext_<이름>` 모듈로 import 하고 `register` 를 부른다. 결과의 도구 풀과 명령 목록을 `AppContext` 에 싣고, `register_commands` 가 명령을 붙인다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/extension_loader.py` | app | `ExtensionContext`, `ExtensionCommand`, `ExtensionLoader`, `import_extension` |
| `src/ash_industry/app/infra_builder.py` | app | `build_agent_tools`, `register_commands` 의 확장 명령 등록 |
| `src/ash_industry/app/app_context.py` | app | `agent_tools`, `extension_commands` |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_extension_extension_loader.py` |
| 단위 | `tests/unit/test_agent_registry_infra_builder.py`(확장 도구가 main 레지스트리에 없음, 기억이 있을 때만 생기는 도구) |

**보안**: 확장은 백엔드 프로세스 안에서 도는 신뢰하는 코드다. 사용자 도구와 플러그인처럼 본인이 둔 디렉터리만 읽는다. 확장 도구도 승인 규칙과 MCP 정책 밖의 일반 도구 경계(`ask`, `never`)를 따른다.

**제약과 미구현**: 기동 때 한 번 읽고 파일을 바꿔도 다시 읽지 않는다(`# ponytail`, 도구 디렉터리처럼 감시가 필요해지면 `ExtensionWatcher` 에 더한다). 확장의 의존성은 플랫폼 환경에 있어야 한다.

---

### external: 외부 트리거

**설명**: 선언한 외부 소스(MCP 서버의 툴)를 소스별 주기로 훑어 새 사실만 inbox 에 쌓고 성찰을 깨워, 에이전트가 외부 변화를 근거로 먼저 말하게 한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `~/.ash/external_sources/*.yaml` | 소스별 주기 폴링, 이미 본 이벤트는 `~/.ash/external_seen.jsonl` 로 걸러 재발화 없음. 새 이벤트가 있으면 `[ExternalEventPoller] N new event(s)` 를 info 로 남긴다 |
| JSON 이 아닌 글 목록(workspace-mcp 의 메일 검색, 일정 목록) | 메일은 `Message ID` 블록마다, 일정은 `ID:` 가 붙은 줄마다 이벤트 하나(키는 그 id, 제목은 Subject 나 일정 제목). 메일 제목은 `include_headers: true` 일 때만 실린다. `No messages found` 같은 빈 결과 안내는 이벤트가 아니다 |
| 서버가 로그인 안내(`ACTION REQUIRED:`)를 결과로 돌려줌 | 이벤트를 만들지 않고 실패로 본다. 경고는 인증이 풀릴 때 한 번, 돌아올 때 한 번만 남긴다 |
| 새 외부 이벤트 | 성찰 트리거가 깨어나고 세션이 inbox 를 한 번 비워 사고 요청에 싣는다. 사고가 실패했거나 게이트(쿨다운, 답 대기, 화면에 못 보냄)에 막혔거나 사고가 지난 말을 되풀이하면 inbox 앞에 되돌린다 |

**처리 흐름**: `external_loader` 에서 `poller` 로, `mcp_source.poll`, `dedup.unseen`(본 적 없고 inbox 에도 없는 것만 틱 상한까지), `inbox` 적재, `ExternalTrigger` 깨우기, `AgentSession.reflect` 의 `_drain_external_events`, 전했으면 `inbox.settle`(그제야 `dedup.mark` 로 본 것으로 적는다), 말하지 못하면 `inbox.put_back` 순. 본 것으로 적는 시점이 전달 뒤라 그 전에 백엔드가 죽은 이벤트는 다음 조회 때 다시 온다. 꺼냈지만 아직 settle 되지 않은 키는 inbox 가 들고 있어 그 사이 조회가 같은 이벤트를 다시 넣지 않는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/external/external_loader.py` | core | 외부 소스 YAML 을 `ExternalSourceSpec` 목록으로 |
| `src/ash_industry/core/external/external_protocol.py` | core | 외부 소스 기본 클래스 |
| `src/ash_industry/core/external/external_types.py` | core | 외부 사실 1건의 모델 |
| `src/ash_industry/core/external/mcp_source.py` | core | MCP 툴 원문을 외부 이벤트로 바꾸는 소스 |
| `src/ash_industry/core/external/dedup.py` | core | 원문을 이벤트로 쪼개고 이미 본 것을 거른다 |
| `src/ash_industry/core/external/inbox.py` | core | 앱 레벨 외부 이벤트 큐 |
| `src/ash_industry/core/external/poller.py` | core | 소스별 주기 폴링과 성찰 트리거 깨우기 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_external_dedup.py` |
| 단위 | `tests/unit/test_external_external_loader.py` |
| 단위 | `tests/unit/test_external_external_protocol.py` |
| 단위 | `tests/unit/test_external_external_types.py` |
| 단위 | `tests/unit/test_external_inbox.py` |
| 단위 | `tests/unit/test_external_mcp_source.py` |
| 단위 | `tests/unit/test_external_poller.py` |
| 통합 | `tests/integ/test_external.py` |
| 통합 | `tests/integ/test_crash_recovery.py`(전한 뒤 본 것으로 적기 전에 죽은 이벤트는 다음 조회에 정확히 한 번 더 온다) |

**제약과 미구현**: 상한을 넘은 항목은 소스가 다음 조회 때 다시 줄 때만 들어온다. inbox 가 200건을 넘으면 오래된 것부터 버린다. inbox 는 메모리라 전하기 전에 죽으면 비지만, 본 것으로 적히지 않았으므로 소스가 다시 주는 한 다시 들어온다. 성찰이 꺼낸 뒤 사고가 실패하거나 게이트에 막힌 이벤트는 inbox 앞에 되돌려 전할 때까지 성찰마다 다시 오른다(`# ponytail`).

---

### focus: Focus 모드

**설명**: 세션마다 작업 하나를 열고, 매 턴 분석, 기록, 진행, 조사 sub-agent 를 돌려 Web HUD 의 네 영역(REFERENCE, LOG, ANALYSIS, PROGRESS)을 채우고 메인 에이전트의 시스템 프롬프트에 작업 맥락을 붙인다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/focus <작업>`, 음성 "포커스 모드 <작업>" | 작업 시작, 첫 분석과 단계 계획을 `ASH_FOCUS__READY_TIMEOUT_SEC` 까지 기다린 뒤 작업 문장으로 첫 응답. 이미 작업이 있으면 거절 |
| `/focus stop` (`off`, `종료`) | 종료, `focus_state{active:false}`. 두 번째부터는 아무것도 하지 않음 |
| `/focus` | 진행률과 단계 텍스트 |
| 매 턴 | `focus_panel{area, markdown, busy}`, `focus_state{state}` |
| 조사 지시에 무엇을 찾을지 없음("레퍼런스 검색") | 레퍼런스 일꾼을 부르지 않고 `[주제 필요]` 한 줄을 레퍼런스에 남긴다(`focus_types.topicless`, 순수). 메인 에이전트 덧붙임이 그 줄을 보면 기억으로 주제를 짐작하지 않고 한 번 묻는다. 일꾼 지시문에도 같은 규칙이 있어 걸러지지 않은 지시도 짐작하지 않는다 |

**처리 흐름**: `ws_router` 가 디스패처보다 먼저 `focus_types` 로 명령을 해석하고 `FocusService.handle` 로, `focus_store` 의 활성 표시 배타 생성, `prompts` 로 sub-agent 지시문 조립, 턴 훅(`before_turn`, `after_turn`)에서 sub-agent 실행, `focus_panel` / `focus_state` 전송 순. 영역 일꾼(REFERENCE, ANALYSIS, LOG, PROGRESS)은 장기 기억 없이(`AgentMemoryPolicy(ltm=False)`) 돈다. 요청에 작업과 지시가 다 들어 있고, 사용자 프로필 같은 고정 기억이 짧은 지시("레퍼런스 검색")를 엉뚱한 주제로 끌었기 때문이다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/focus/focus_service.py` | core | 세션별 작업 열고 닫기, 턴마다 sub-agent 넷 실행과 화면 전송 |
| `src/ash_industry/core/focus/focus_store.py` | core | `~/.ash/focus/` 파일 기록과 세션당 활성 작업 하나 보증 |
| `src/ash_industry/core/focus/focus_types.py` | core | 상태, 진행률, 예상 시간, 명령 해석 순수 함수 |
| `src/ash_industry/core/focus/prompts.py` | core | sub-agent 역할 지시문과 메인 에이전트 맥락 조립 |
| `src/ash_industry/ui/web/static/app/focus.js` | ui | Focus 레이아웃과 네 영역 렌더, 음성 키워드 해석 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_focus_focus_service.py` |
| 단위 | `tests/unit/test_focus_focus_store.py` |
| 단위 | `tests/unit/test_focus_focus_types.py` |
| 통합 | `tests/integ/test_focus.py` |

**제약과 미구현**: Web HUD 에서만 쓸 수 있다(ws 밖의 디스패처는 안내만 돌려준다). Focus 동안 🔔 는 보내지 않는다. 분석 결과는 이번 응답이 아니라 다음 응답에 들어간다(첫 지시만 기다린다).

---

### goal: 목표

**설명**: 대화 중에 맡긴 목표를 기록하고 스케줄러에 차례를 걸어, 대화 밖에서 에이전트가 한 단계씩 진행하고 새로 알릴 것만 알린다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/goal <문장>`, `goal` 도구(맡기기) | `~/.ash/goals/<id>.json` 저장, 스케줄 `goal-<목표 id>` 등록. 같은 목표는 하나 |
| `goal` 도구(지우기, `action=delete`) | 목표 파일과 스케줄 `goal-<목표 id>`(저장 파일 포함)를 지운다. 진행 기록과 알린 항목도 사라져 다시 맡기면 처음부터다. 없으면 "맡은 목표 중에 없다" |
| `/goal` | 목표 목록 |
| `/goal stop <문장>` | 그 목표의 차례를 멈춘다 |
| 차례마다 | 새로 알릴 항목이 있을 때만 ws `reminder{kind:"goal", label:"목표: ..."}` |
| 에이전트가 `완료: 예` 로 답한 차례 | 목표는 열린 채로 두고 "그만 챙길까요?" 를 `ask-done` 항목으로 한 번만 알린다. 닫는 것은 `/goal stop` 이나 `goal` 도구 멈추기뿐이다 |

**처리 흐름**: `goal_cmd` 또는 `GoalTool` 에서 `goals_store` 저장과 `SchedulerService` 등록으로, 차례마다 `runner` 가 프롬프트를 짓고 경계 안의 도구로 에이전트를 돌려 `goals_types` 로 답을 읽고 알릴 항목을 고르는 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/goals/goals_store.py` | core | id 마다 JSON 파일 하나인 목표 저장소 |
| `src/ash_industry/core/goals/goals_types.py` | core | 목표 모델, 자연 키, 답 해석, 알릴 항목 고르기 |
| `src/ash_industry/core/goals/runner.py` | core | 목표 한 차례 실행 |
| `src/ash_industry/core/goals/tool.py` | core | `goal` 도구(맡기기, 목록, 멈추기, 지우기) |
| `src/ash_industry/core/slash/goal_cmd.py` | core | `/goal` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_goal_goal_cmd.py` |
| 단위 | `tests/unit/test_goal_goals_store.py` |
| 단위 | `tests/unit/test_goal_goals_types.py` |
| 단위 | `tests/unit/test_goal_runner.py` |
| 단위 | `tests/unit/test_goal_tool.py` |
| 통합 | `tests/integ/test_goal.py`(정각 차례부터 대화 전달과 정산, 같은 결과면 침묵, 지나친 정각 따라잡기, 못 건넨 항목 재시도) |
| 통합 | `tests/integ/test_crash_recovery.py`(건넨 뒤 정산 전에 죽은 항목은 다음 차례에 한 번 더 건네고 한 번만 적힌다) |

**제약과 미구현**: 알린 직후 정산 전에 죽으면 다음 차례에 같은 항목을 한 번 더 알린다(`# idempotent`). 결과가 바뀐 차례는 도구를 두 번 부른다(`# ponytail`).

---

### ion: Ion

**설명**: 백엔드와 별개의 컨테이너 `ash-ion` 가 백엔드 프로세스와 에이전트별 작업 상태를 지켜보다, 백엔드가 죽거나 멈추거나 한 에이전트가 조용히 실패하면 사고를 열어 한 번 알리고(Web Push, SSE), 답에 따라 재기동하거나 작업을 멈춘다. 재기동 권한은 Docker 소켓 프록시(조회와 restart, stop 만)를 거친다. `/ion/*` HTTP 는 공개 API 라 확장(예: 감시 담당 에이전트의 도구)이 대화로 사고를 읽고 답할 수 있다. 에이전트가 오래 조용한 것은 사고가 아니다(에이전트는 하루 넘게 말이 없을 수 있다). Ion 은 조용히 지켜보다 오류와 중단에만 움직인다. 사고 제목은 지표의 `name`(브랜드 이름)으로 쓰고 사고 id 와 `target` 은 에이전트 id 다. Ion 컨테이너에는 LLM 이 없어 백엔드가 죽어 있는 동안은 띠와 푸시가 전부다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `GET /api/platform/metrics` | 프로세스 자원(psutil), 이벤트 루프 지연(1초 하트비트의 최근 60초 최대), 에이전트별 작업 수, 연속 실패, 마지막 성공, 열린 세션 수, 켜진 스케줄 유무, 마지막 활동 시각(세션 updated_at), 화면에 보일 이름(`name`) |
| 관측값의 흐름(`health_rules.evaluate`) | 신호: 백엔드 무응답(3회 연속), 재시작 루프(10분 3회), 루프 정지(5초 2회), 메모리(limit 85% 5분), 에이전트 연속 실패(3회), 스케줄 정체(9~21시, 직전 예정 시각 뒤 성공이 없고 2시간 지남. 예정 시각을 모르는 옛 백엔드는 마지막 성공에서 2시간). 하루 1회 스케줄은 그날 차례가 성공했으면 조용하다. 작업 파일이 생기거나 다시 켜지기 전의 슬롯은 예정 시각이 아니라, 저녁에 넣은 체크인의 낮 차례로는 울리지 않는다(`SchedulerService.prev_run`, `_since`). 장기 침묵은 신호가 아니다(#238) |
| 신호와 시각(`incident_id`) | `종류:대상:연 시각`. 같은 신호에 열린 사고가 있으면 새로 열지 않는다 |
| `IncidentStore` | `~/.ash/ion/incidents.json`. 같은 id 는 하나, 알림과 답은 처음 값만 남는다 |
| 감시 루프(15초, 지표와 컨테이너 통계는 60초) | 사고 열기와 알림 한 번, 신호가 사라지면 닫기 |
| `GET /ion/status`, `GET /ion/events` | 상태 한 장, 사고 이벤트 SSE |
| `GET /ion/incidents?closed=1&limit=N`, `GET /ion/logs?since_ms&until_ms&lines` | 닫힌 사고까지 최신순, 백엔드 컨테이너 로그(프록시의 logs, 다중화 프레임을 풀어 글로) |
| `POST /ion/incidents/{id}/respond` `{action}` | `restart`, `stop`, `pause`, `ignore`. 사고당 한 번만 행동 |
| HUD ION 띠와 끼어들기(`src/ash_industry/ui/web/static/app/ion.js`) | 열린 사고를 헤더 아래 한 줄씩, 그리고 지금 보는 어느 에이전트의 대화에든 ION 카드로 보이고 버튼으로 답한다. 심각도(`severity`: critical 은 무응답, 재시작 루프, 멈춤. warning 은 메모리, 연속 실패, 정체)로 구체 뒤 배경을 물들인다. SSE 로 바로 갱신, 데스크톱 앱이면 OS 알림. 답한 사고는 띠에서 빠진 뒤에도 서버가 닫을 때까지 기억해, 1분 폴링이 같은 사고의 카드를 다시 끼우지 않는다. `docs/view_spec.md` |
| `~/.ash/ion/subscriptions.json` | Postgres 의 푸시 구독을 60초마다 복사. DB 가 죽어도 알림이 나간다 |

**처리 흐름**: 백엔드는 `JobBoard` 기록(연속 실패 수 `fail_streak` 포함)과 스케줄 작업의 에이전트, 열린 세션, `LoopLagMonitor` 를 `PlatformMetricsService` 가 한 장으로 접어 `platform_router` 가 낸다. Ion 쪽은 `watch_service` 가 `backend_client`(health, metrics, jobs)와 `docker_client`(inspect, stats)로 관측해 `health_rules` 에 넣고, 신호마다 `incident_store` 에 사고 하나를 열어 알림(`ion_cli` 의 푸시, `ion_app` 의 SSE)을 한 번 보내며, 답(`respond`)은 처음 것만 행동으로 옮긴다. 앱은 nginx 의 `/ion/` 로 붙는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/platform/metrics_service.py` | core | 에이전트별 작업 지표와 프로세스 지표 |
| `src/ash_industry/core/platform/loop_lag.py` | core | 이벤트 루프 지연 하트비트 |
| `src/ash_industry/ui/web/router/platform_router.py` | ui | `GET /api/platform/metrics` |
| `src/ash_industry/core/workflow/job_board.py` | core | `fail_streak` 기록 |
| `src/ash_industry/ion/health_rules.py` | ion | 관측값 → 신호. 순수 함수 |
| `src/ash_industry/ion/incident_store.py` | ion | 사고 기록 파일 |
| `src/ash_industry/ion/ion_config.py` | ion | 설정(`ASH_ION__*`, 푸시 키와 DSN 은 백엔드 변수 되쓰기) |
| `src/ash_industry/ion/watch_service.py` | ion | 감시 루프, 사고 열고 닫기, 답에 따른 행동 |
| `src/ash_industry/ion/docker_client.py` | ion | 소켓 프록시 클라이언트. 허용 서비스만. `logs` 와 `demux_logs` |
| `src/ash_industry/ion/backend_client.py` | ion | 백엔드 health, metrics, jobs, 작업 끄기 |
| `src/ash_industry/ion/push_cache.py` | ion | 푸시 구독 파일 복사 |
| `src/ash_industry/ion/ion_app.py` | ion | `/ion/*` HTTP 와 SSE. `POST /ion/restart` 는 사고 없이 백엔드를 재기동한다(SET 화면 RESTART BACKEND) |
| `src/ash_industry/ion/ion_cli.py`, `__main__.py` | ion | 조립과 기동(`python -m ash_industry.ion`, 설치 뒤에는 `ash-ion`) |
| `docker-compose.yml`, `nginx/nginx.conf` | ion | `docker-socket-proxy`, `ash-ion` 서비스와 `/ion/` 경로 |
| `src/ash_industry/ui/web/static/app/ion.js` | ui | HUD ION 띠(상태 읽기, SSE, 버튼 응답, OS 알림) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_platform_metrics_service.py` |
| 단위 | `tests/unit/test_platform_loop_lag.py` |
| 단위 | `tests/unit/test_ion_health_rules.py` |
| 단위 | `tests/unit/test_ion_incident_store.py` |
| 단위 | `tests/unit/test_workflow_job_board.py`(`fail_streak`) |
| 단위 | `tests/unit/test_ion_ion_config.py`, `test_ion_docker_client.py`(logs, demux), `test_ion_backend_client.py`, `test_ion_push_cache.py`, `test_ion_watch_service.py`, `test_ion_health_rules.py`, `test_ion_incident_store.py`(recent) |
| 통합 | `tests/integ/test_platform.py`(지표 API), `tests/integ/test_ion.py`(무응답 → 사고 → 답 → 재기동 한 번, 접근 키) |

**제약과 미구현**: 모바일 푸시의 버튼 답은 모바일 앱 저장소의 서비스 워커가 맡아야 해서 아직 없다. 폰에서는 푸시를 받고 HUD(`/m/` 또는 `/`)를 열어 띠에서 답한다. 데스크톱 OS 알림은 HUD 페이지가 띄우므로 앱 창이 닫혀(트레이) 있어도 오지만 앱 자체가 꺼져 있으면 없다. 메모리 신호는 컨테이너에 memory limit 이 없으면 Docker 가 호스트 전체를 한도로 줘 거의 켜지지 않는다. 프로필별 메모리는 한 프로세스라 못 나눈다(`# ponytail`, Tavu 가 별도 워커로 분리될 때). Docker Desktop 자체가 죽으면 Ion 도 같이 죽는다.

### journal: 자기 성찰 저널

**설명**: 장기 기억에 쌓인 최근 사고 로그를 LLM 으로 성찰해 저널 항목(`source=journal`)으로 남기고 보여 준다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/journal` | 최근 저널 |
| `/journal write` | 새 저널 항목 작성 |

**처리 흐름**: `journal_cmd` 에서 `ReflectionJournaler` 로, `MemoryService` 의 사고 로그 조회, LLM 성찰, 저널 항목 저장 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/journal/journaler.py` | agent_layer | 사고 로그 성찰과 저널 항목 저장 |
| `src/ash_industry/core/slash/journal_cmd.py` | core | `/journal` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_journal_journal_cmd.py` |
| 단위 | `tests/unit/test_journal_journaler.py` |
| 통합 | 없음. 실제 저장소에 사고 로그를 쌓아 저널을 쓰는 시나리오가 아직 없다 |

**제약과 미구현**: 사고(`thought.enabled`)가 꺼져 있으면 `/journal` 이 등록되지 않는다.

---

### mcp: MCP 도구

**설명**: 설정한 MCP 서버의 툴을 열거해 `AshTool` 로 감싸 도구 레지스트리에 등록하고 호출을 중계한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 설정 `mcp_servers`(`ASH_MCP_SERVERS` JSON 배열) | 서버마다 툴이 에이전트 도구로 보인다. `transport` 는 `stdio`, `http`(SSE), `streamable-http`(`/mcp`) |
| 에이전트의 MCP 툴 호출 | MCP 서버 응답을 도구 결과로 |
| Docker: `mcp/servers.yaml` | `ash-mcp` 컨테이너가 항목마다 프로세스 하나를 포트 하나에 띄운다(`mcp/mcp_launcher.py`, 죽으면 2, 5, 15, 30초 backoff 로 다시). 백엔드는 `http://ash-mcp:<포트>/mcp` 로 붙는다. 첫 항목은 Google Workspace(`workspace-mcp` 2.5.0, Gmail 과 Calendar), 둘째는 행정문서 `docs`(`packages/docs_mcp`, 포트 8001) |
| Docker: `mcp/external_sources/*.yaml` | 백엔드의 `~/.ash/external_sources` 에 읽기 전용으로 붙어 `external` 기능의 주기 조회가 된다. 개인 값(라벨, 계정)이 들어가 `*.yaml` 은 git 에 올리지 않고 `google.yaml.example` 을 복사해 쓴다(안 읽은 메일 5분, 다가오는 일정 10분) |

**처리 흐름**: `InfraBuilder` 에서 `MCPToolLoader` 로, `_open_session`(transport 별 연결과 초기화), 툴 열거, `MCPToolWrapper` 등록, 호출 중계 순. 열거와 호출이 같은 세션 열기를 쓴다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/tools/mcp_loader.py` | core | MCP 툴 열거, 래핑, 등록, 호출 중계. transport 셋 |
| `mcp/mcp_launcher.py` | mcp(컨테이너) | servers.yaml 의 서버를 자식 프로세스로 띄우고 다시 띄운다. 환경변수 치환은 순수 함수 |
| `mcp/servers.yaml`, `mcp/Dockerfile` | mcp(컨테이너) | 서버 목록과 이미지(uv, node). Python 서버는 `uv tool install` 에 버전을 박는다 |
| `mcp/external_sources/google.yaml.example` | mcp(컨테이너) | Gmail, Calendar 주기 조회 선언 예시. 복사본 `google.yaml` 은 git 밖 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_mcp_mcp_loader.py` |
| 단위 | `tests/unit/test_mcp_mcp_launcher.py` |
| 통합 | `tests/integ/test_mcp.py` |

**보안**: MCP 컨테이너의 포트는 `127.0.0.1` 에만 열고(Google OAuth 콜백 때문에 `MCP_GOOGLE_PORT`, 기본 8808 하나), 인증 토큰은 볼륨 `mcp_data` 에만 남는다. Google 자격증명은 `.env` 에서 컨테이너 환경으로만 간다. Google 쓰기 도구(send, draft, manage, modify 계열)의 승인, 도구별 허용, 인자 고정은 MCP 정책(`mcp_policy`)이 정한다. 쓰기 계열의 기본은 ask 다.

**제약과 미구현**: 서버마다 포트 하나라 `ASH_MCP_SERVERS` 도 서버마다 한 항목이다. 한 엔드포인트로 모으는 게이트웨이는 서버가 다섯 개쯤 넘을 때(`# ponytail`). MCP 서버에는 자체 인증이 없어 호스트 안의 아무 프로세스나 그 포트로 Gmail 도구를 부를 수 있다(단일 사용자 로컬 전제). 첫 Google 로그인은 브라우저에서 사람이 한 번 해야 한다.

---

### mcp_policy: MCP 도구 권한

**설명**: MCP 도구 호출마다 정책(서버, 도구, 에이전트)과 도구 종류로 allow, ask, deny 를 판정하고, ask 는 기존 승인 띠로 묻고, 모든 판정과 결과를 기록한다. Zapier MCP 의 액션별 켜고 끄기, 실행 전 확인, 인자 고정, 호출 기록에 해당한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `~/.ash/mcp_policy.yaml`(`security.mcp_policy_path`) | `defaults`(종류별 기본: read allow, write ask, unknown ask), `servers.<서버>.lock`(그 서버 모든 도구에 거는 인자 고정, 예: `{user_google_email: [계정]}`), `servers.<서버>.tools.<도구>` 의 `mode`, `lock`(인자 고정, `{to: [허용 값]}`. 같은 인자는 도구 쪽이 이긴다), `calls_per_hour`, `agents.<에이전트>` 의 `servers`(쓸 수 있는 서버)와 `deny`(막는 도구). 없으면 기본값. 개인 값이 들어가므로 볼륨 안에만 있고 git 에 올리지 않는다 |
| 도구 종류 | 서버의 도구 주석(`readOnlyHint`, `destructiveHint`)으로, 없으면 이름 앞머리(`get_`, `list_`, `search_` ... 는 read, `send_`, `manage_`, `delete_` ... 는 write, 그 밖은 unknown)로 가른다 |
| 호출 판정 순서 | 인자 고정 위반 → 도구 `deny` → 에이전트 제한 → 시간당 상한(기록의 지난 한 시간 allow, ask 수) → 도구 `mode` → 종류별 기본값. deny 는 묻지 않고 도구 결과에 이유를 적어 돌려준다(`policy` 판정). ask 는 승인 띠에 `google.send_gmail_message(to=…)` 와 이유를 보이고 "항상 허용"은 그 도구 전체(`*`)로 에이전트 승인 규칙에 남는다(인자 고정은 그 뒤에도 먼저 본다). allow 는 바로 실행 |
| 스케줄, 목표 작업 | 같은 문을 쓴다. 물을 사람이 없어 ask 도구는 실행하지 않고 로그에 남긴다. 그 에이전트의 auto mode 가 켜져 있으면 허용하고 호출 기록에 `auto` 줄을 남긴다 |
| `GET /api/mcp/policy`, `PUT /api/mcp/policy`, `GET /api/mcp/audit` | 정책 문서와 도구별 지금 판정(`agent` 쿼리의 에이전트 기준, 기본 main), 정책 통째 교체(검증 뒤 파일에 쓰고 바로 적용), 최근 호출 기록(`docs/api_spec.md`) |
| SET 화면 MCP 표 | 도구마다 모드, 시간당 상한, 인자 고정을 고치고 SAVE. 아래에 최근 호출 50건(`docs/view_spec.md`) |
| `~/.ash/mcp_audit.jsonl`(`security.mcp_audit_path`) | 판정 줄(`call`: 시각, 에이전트, 서버, 도구, 판정, 이유, 인자 요약), auto mode 가 ask 판정을 묻지 않고 허용한 줄(`auto`: 에이전트, 서버, 도구. 판정 줄 바로 뒤), 결과 줄(`result`: 성공 여부, 오류 200자. 서버가 거절이나 오류로 답한 것도 실패로 남는다). 비밀값처럼 보이는 인자는 `***`. 최근 500줄을 메모리에 두고 파일은 1000줄에서 500줄로 다시 쓴다 |
| HUD TOOLS 목록과 `/api/tools` 의 `approval` | MCP 도구는 정책 판정이 ask 일 때 🔒 |

**처리 흐름**: `MCPToolLoader` 가 도구를 `McpGate` 에 색인(서버, 종류), 세션별 `DefaultSandbox.decide` 가 위험 명령 검사 다음에 `McpGate.evaluate`(순수 `mcp_policy.decide` + 기록), deny 면 `policy`, ask 면 기존 승인 흐름, allow 면 실행, `MCPToolWrapper` 가 결과를 기록 순. `PUT` 은 `mcp_router` 가 pydantic 으로 검증해 `McpGate.update`(저장 + 적용).

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/policy/mcp_policy.py` | core | 정책 모델, 도구 종류, 판정, 설명 한 줄, 정책 왕복(순수) |
| `src/ash_industry/core/policy/mcp_policy_store.py` | core | 정책 YAML 읽기와 임시 파일 뒤 교체 쓰기 |
| `src/ash_industry/core/policy/mcp_audit.py` | core | 호출 기록 jsonl, 최근 조회, 시간당 호출 수 |
| `src/ash_industry/core/policy/mcp_gate.py` | core | 도구 색인, 판정과 기록, 화면용 판정, 정책 갱신 |
| `src/ash_industry/core/policy/sandbox.py` | core | 위험 명령 뒤 MCP 문에 묻고 ask 는 승인 흐름으로 |
| `src/ash_industry/ui/web/router/mcp_router.py` | ui | 정책과 기록 REST |
| `src/ash_industry/ui/web/static/app/settings.js` | ui | SET 화면 MCP 표와 호출 기록 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_policy_mcp_policy.py` |
| 단위 | `tests/unit/test_policy_mcp_audit.py` |
| 단위 | `tests/unit/test_policy_mcp_gate.py` |
| 단위 | `tests/unit/test_policy_sandbox.py` |
| 단위 | `tests/unit/test_mcp_mcp_loader.py` |
| 통합 | `tests/integ/test_mcp_policy.py` |

**멱등**: 같은 정책을 두 번 저장해도 파일은 같고, 같은 호출의 판정은 같다(기록만 한 줄 더). 정책 파일이 없으면 기본값으로 돈다.

**보안**: 인자 고정은 승인과 "항상 허용"보다 먼저 본다. 기록에는 인자 요약만 남고 token, secret, password 가 든 이름의 값은 가린다. REST 는 다른 `/api/*` 와 같은 접근 키 검사를 받는다.

**제약과 미구현**: 도구 종류를 이름 앞머리로 가르는 것은 추정이라 새 서버의 낯선 이름은 unknown(묻는다)으로 간다. "항상 허용"은 도구 단위라 인자별 허용은 `lock` 으로만 좁힌다. 에이전트별 정책은 파일로만 고친다(화면은 서버, 도구 표만). 시간당 상한은 메모리의 최근 500줄로 세어 아주 잦은 도구는 상한이 느슨해질 수 있다.

---

### memory: 에이전트 메모리

**설명**: (사용자, 에이전트, 세션) 범위를 아는 장기 기억(일화, 의미, 절차)과 세션 작업 기억(STM 최근 턴 창)을 두고, 턴 전 회상, 쓰기, 조용할 때의 공고화를 맡는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 매 턴 | 최근 `stm_turns` 턴 가운데 마지막 메시지에서 `stm_max_age_hours`(기본 24시간) 안의 턴만 창에 두고(마지막 턴은 늘 둔다. 며칠 전 대화가 창에 남으면 "목록 보여줘" 같은 짧은 말이 그 대화로 이어졌다), 빠진 턴은 일화 회상으로만 돌아온다. 범위 규칙으로 고른 기억을 프롬프트에 싣고(회상 블록은 추출 사실의 출처 턴까지 후보에 넣어 질의 관련도로 다시 매김), 턴 일화(EDM)를 남긴다. 일화 metadata 의 `manifest` 에 그 턴의 모델, 프로바이더, 지시문 해시, 도구 목록 해시가 남아 모델이나 지시문을 바꾼 뒤 성패를 가를 수 있다(`prompt_measure.turn_manifest`). 답이 1,000자를 넘으면 나머지를 조각 일화(최대 2개)로 남긴다 |
| `/remember <내용>`, `/remember list`, `/remember search <키워드>`, `/remember forget <id>` | 장기 기억 저장, 나열, 검색, 삭제 |
| `/compact` | 현재 세션을 요약해 장기 기억에 저장 |
| `recall_episodes` 도구 | 부른 에이전트의 지난 턴 일화를 작업 종류, 성패, 기간으로 회상 |
| 사용자가 조용할 때 | daemon 틱에 얹혀 활성 세션의 일화에서 "주제: 값" 사실 추출(사실마다 내용이 가장 많이 겹치는 턴을 출처로 남김), 같은 작업 종류의 성공 턴 일화가 3번 쌓이면 절차 초안 정제(`procedures`) |

**처리 흐름**: `MemoryService.observe` 에서 `working.window` 와 `deixis` 로 창과 지칭을 정하고, `scope` 와 `access` 로 읽을 범위를 계산해 `stores` 조회, `retrieval.scoring` 과 `cues` 로 순위, `remember` 쓰기는 `long_term` 정책 적용, 공고화는 `consolidation.idle` 에서 `semantic_extract` 순.

**커버리지 재검색**(`memory.coverage_recall`, 기본 꺼짐): 회상 블록을 고를 때 사고 모델이 질문에서 기억으로 찾을 대상(사람, 장소, 물건, 일)을 최대 4개 뽑는다. 1차 회상과 함께 돌고 1.5초를 넘기거나 실패하면 1차 결과만 쓴다. 대상 이름이 회상 항목 글에 없고 벡터 유사도도 0.6 미만이면 빠진 것으로 보고, 빠진 대상마다 그 이름으로 한 번 더 찾아 창 안의 턴과 이미 보인 항목을 거른 첫 항목을 1차 결과의 뒷순위와 바꾼다. 회상 개수는 늘지 않고 1차 1순위는 늘 남는다. NVIDIA auto-ontology 의 entity coverage(질문 대상 추출, 후보 검색, 덮였는지 채점)를 옮겼고, 채점은 LLM 대신 글자와 벡터로 한다. 실서비스 조건(k=3, 답과 판정 gpt-4o-mini)에서 기준선(`turns+src`) 대비 이김과 짐은 LongMemEval-s 1 대 0, PersonaMem-v2 7 대 4(p=0.55), MINT-Eval 0 대 0 이다. 노린 multi-session(0.11)과 multi-hop(0.12)은 그대로라 기본은 꺼 둔다(`memory_net_value --coverage`, results.json `memory_net_value.coverage`).

**대상 타임라인**(`memory.timeline_recall`, 기본 꺼짐, 커버리지 재검색이 켜져 있어야 돈다): 질문이 세기, 순서, 기간, n번째를 물으면(`is_aggregate`, 정규식) 커버리지가 뽑은 대상마다 그 이름이 글자로 나오는 일화만 모아 날짜, 세션 안 턴 번호, 조각 번호 순으로 늘어놓은 `[대상 타임라인] 이름: 언급 n건` 블록을 회상 블록 뒤에 붙인다. 개수는 코드가 세고, 대상 하나에 40줄(줄마다 이름 둘레 100자)을 넘으면 최근 것만 남기고 그렇다고 적는다. 벡터로만 비슷한 일화는 넣지 않는다(세는 질문에 다른 대상이 섞이지 않게). 별칭("엄마"와 "어머니")은 합치지 않는다(`# ponytail`). 저장소에서 읽은 시각은 로컬(naive)로 되돌린다. 예전에는 UTC 로 돌려 회상 블록의 날짜가 9시간 앞당겨졌다. 커버리지 재검색 대비 이김과 짐은 LongMemEval-s 1 대 0, PersonaMem-v2 1 대 0, MINT-Eval 1 대 1 이고 temporal-reasoning(0.0), counting(0.0), ordering(0.0)은 그대로라 기본은 꺼 둔다. 타임라인이 붙은 문항은 LongMemEval-s 60 중 19, MINT-Eval 40 중 12 다. MINT-Eval 순서 문항은 뽑은 대상 이름이 일화 글과 맞지 않아 블록이 비었고, LongMemEval-s 시간 문항은 블록이 붙어도 답 모델이 날짜 계산을 못 해 "모름" 으로 답했다(`memory_net_value --timeline`, results.json `memory_net_value.timeline`).

**정정 되먹이기**: 턴이 끝날 때 사용자 발화가 정정 표현("아니", "그게 아니라", "틀렸어", "이제는", "actually", "no," 등, `is_correction`)이고 이번 턴에 의미 사실이 회상돼 있었으면, 그 턴만 바로 사실 추출에 넣는다. 추출기에 `[정정 전 사실]` 을 함께 보여 같은 주제 이름을 쓰게 하고, `remember` 의 같은 주제 대체로 옛 사실을 `superseded_by` 로 잇는다. 뽑은 턴은 추출 완료로 표시해 공고화가 다시 뽑지 않는다. 예전에는 조용한 틱의 공고화까지 틀린 사실이 계속 회상됐다. auto-ontology 의 "certified corrections fold back" 을 옮겼다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/memory/memory_service.py` | memory | observe, recall, recent, remember, 공고화 |
| `src/ash_industry/memory/memory_types.py` | memory | 기억 종류와 항목 모델 |
| `src/ash_industry/memory/scope.py` | memory | 메모리 범위와 읽기 상속 규칙 |
| `src/ash_industry/memory/access.py` | memory | 에이전트별 층 읽기 정책 |
| `src/ash_industry/memory/consolidation/compaction.py` | memory | 메시지 묶음 요약기(`/compact`) |
| `src/ash_industry/memory/consolidation/idle.py` | memory | 유휴 공고화 |
| `src/ash_industry/memory/consolidation/semantic_extract.py` | memory | 일화에서 사실 추출 |
| `src/ash_industry/memory/long_term/episodic.py` | memory | 일화 기억 정책 |
| `src/ash_industry/memory/long_term/semantic.py` | memory | 의미 기억 대체와 간섭 후보 |
| `src/ash_industry/memory/long_term/correction_detect.py` | memory | 사용자 발화가 사실을 바로잡는 말인지 가리기(순수 함수) |
| `src/ash_industry/memory/long_term/fact_source.py` | memory | 추출 사실의 출처 턴 고르기와 출처 발췌(발췌는 평가 비교군만, 순수 함수) |
| `src/ash_industry/memory/long_term/procedural.py` | memory | 스킬 파일을 읽기 전용 절차 기억으로 노출 |
| `src/ash_industry/memory/retrieval/cues.py` | memory | 단서 겹침 점수 |
| `src/ash_industry/memory/retrieval/coverage_extract.py` | memory | 질문에서 기억으로 찾을 대상을 뽑는 LLM 경계 |
| `src/ash_industry/memory/retrieval/coverage_grade.py` | memory | 대상이 회상 항목에 덮였는지 가리기, 같은 개수 안에 섞기(순수 함수) |
| `src/ash_industry/memory/retrieval/timeline_build.py` | memory | 집계형 질문 가리기, 대상별 일화 시간순 블록(순수 함수) |
| `src/ash_industry/memory/retrieval/scoring.py` | memory | recency, importance, relevance 합성 점수 |
| `src/ash_industry/memory/stores/store_protocol.py` | memory | 장기 기억 저장소 기본 클래스 |
| `src/ash_industry/memory/stores/in_memory.py` | memory | 프로세스 메모리 저장소 |
| `src/ash_industry/memory/stores/postgres.py` | memory | PostgreSQL 장기 기억 저장소 |
| `src/ash_industry/memory/working/state.py` | memory | 작업 기억 상태와 저장소 기본 클래스 |
| `src/ash_industry/memory/working/window.py` | memory | 최근 턴 창(턴 수와 나이로 자름, tool 짝 보존) |
| `src/ash_industry/memory/working/deixis.py` | memory | 상대 지칭 해석 |
| `src/ash_industry/memory/working/in_memory.py` | memory | 작업 기억 메모리 저장소 |
| `src/ash_industry/memory/working/postgres.py` | memory | 작업 기억 PostgreSQL 저장소 |
| `src/ash_industry/core/tools/episodes.py` | core | `recall_episodes` 도구 |
| `src/ash_industry/core/slash/remember_cmd.py` | core | `/remember` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_memory_access.py` |
| 단위 | `tests/unit/test_memory_compaction.py` |
| 단위 | `tests/unit/test_memory_correction_detect.py` |
| 단위 | `tests/unit/test_memory_coverage_extract.py` |
| 단위 | `tests/unit/test_memory_coverage_grade.py` |
| 단위 | `tests/unit/test_memory_timeline_build.py` |
| 단위 | `tests/unit/test_memory_cues.py` |
| 단위 | `tests/unit/test_memory_deixis.py` |
| 단위 | `tests/unit/test_memory_embeddings.py` |
| 단위 | `tests/unit/test_memory_episodes.py` |
| 단위 | `tests/unit/test_memory_episodic.py` |
| 단위 | `tests/unit/test_memory_fact_source.py` |
| 단위 | `tests/unit/test_memory_idle.py` |
| 단위 | `tests/unit/test_memory_memory_service.py` |
| 단위 | `tests/unit/test_memory_memory_types.py` |
| 단위 | `tests/unit/test_memory_ops_cmd.py` |
| 단위 | `tests/unit/test_memory_procedural.py` |
| 단위 | `tests/unit/test_memory_remember_cmd.py` |
| 단위 | `tests/unit/test_memory_scope.py` |
| 단위 | `tests/unit/test_memory_scoring.py` |
| 단위 | `tests/unit/test_memory_semantic.py` |
| 단위 | `tests/unit/test_memory_semantic_extract.py` |
| 단위 | `tests/unit/test_memory_state.py` |
| 단위 | `tests/unit/test_memory_store_protocol.py` |
| 단위 | `tests/unit/test_memory_window.py` |
| 통합 | `tests/integ/test_memory.py`(커버리지 재검색이 1차 회상에서 빠진 대상의 기억을 되찾음, 타임라인이 대상의 모든 언급을 시간순으로 늘어놓음, 정정한 턴이 공고화 전에 옛 사실을 대체함 포함) |

**제약과 미구현**: 항목 낱말이 답에 절반 넘게 나와야 쓰였다고 본다. 이력이 줄어 턴 번호를 다시 세면 옛 턴 일화를 덮는다. 조사 목록 휴리스틱으로 명사를 자른다. main 에이전트는 정의 파일이 없어 기본 정책(자기 것만)이다. 긴 답은 조각 2개(약 3,000자)까지만 남긴다. 출처 회상을 켜면 회상 블록이 최근성과 중요도를 쓰지 않는다(모두 `# ponytail`). 출처 회상은 `MemoryService(source_recall=...)` 로 끄고 켜며 기본은 켜짐이다(LongMemEval-s 실서비스 블록 조건 정답률 0.28 → 0.50). Memory Tax(He et al. 2026)의 recursive memory 와 미래 수요 예측은 범위 밖이다.

---

### memory_eval: 메모리 평가

**설명**: jsonl 사례를 in-memory 대상에 넣고 질의해 기능별 지표를 내고, LongMemEval, LoCoMo, PersonaMem-v2, MINT-Eval 원본으로 비교군(rag, raw, turns, turns+src, turns+excerpt)별 증거 재현율, 정답률, RAG 대비 benefit 과 tax 를 잰다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `uv run python -m ash_industry.memory.eval [--suite S] [--summarizer extractive\|llm] [--judge llm\|contains] [--json] [-v]` | 스위트별 지표 |
| `--benchmark longmemeval\|locomo\|personamem\|minteval --path <json> [--limit] [--seed] [--k] [--budget 글자] [--mode rag\|raw\|turns\|turns+src\|turns+excerpt] [--extract llm] [--embedder fake\|config] [--judge llm\|contains]` | 외부 벤치마크 재현율과 정답 판정 |
| `uv run python -m scripts.experiments.memory_net_value [--only ...] [--dry-run]` | 세 벤치마크 층화 표본 × 네 비교군, RAG 대비 benefit, tax, net, 턴 일화 구성 손실(MT-3)을 `results.json` 의 `memory_net_value` 에 쓴다. 임베딩, 사실 추출, 판정은 `~/.ash/benchmarks/cache/` 에 캐시해 다시 돌리면 부르지 않는다 |

**처리 흐름**: `__main__` 에서 `eval_schema` 로 사례 로드, `runner` 가 사례마다 저장소를 비우고 `target` 에 재생, `metrics` 집계 순. 벤치마크는 `adapters` 에서 `benchmark` 로(대화 묶음마다 새 메모리 또는 `rag_baseline` 색인, 노출 글자 예산으로 자름), 선택적으로 `judge`, `probe`, 비교는 `net_value`, 구성 손실은 `turn_loss`, 캐시는 `eval_cache` 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/memory/eval/__main__.py` | memory | 평가 CLI |
| `src/ash_industry/memory/eval/eval_schema.py` | memory | 사례 형식과 로더 |
| `src/ash_industry/memory/eval/runner.py` | memory | 사례 재생과 판정 |
| `src/ash_industry/memory/eval/target.py` | memory | 평가 대상 어댑터 |
| `src/ash_industry/memory/eval/metrics.py` | memory | 판정과 스위트별 집계 |
| `src/ash_industry/memory/eval/faithfulness.py` | memory | 요약 뒤 사실 보존율 |
| `src/ash_industry/memory/eval/fake_embedder.py` | memory | 결정론 임베더 |
| `src/ash_industry/memory/eval/benchmark.py` | memory | 외부 벤치마크 실행, 비교군, 층화 표본, 노출 예산 |
| `src/ash_industry/memory/eval/rag_baseline.py` | memory | naive RAG 비교군(원문 턴 조각, 코사인 top-k) |
| `src/ash_industry/memory/eval/net_value.py` | memory | RAG 대비 benefit, tax, net |
| `src/ash_industry/memory/eval/turn_loss.py` | memory | 정답 턴의 턴 일화 구성 손실 |
| `src/ash_industry/memory/eval/eval_cache.py` | memory | 임베딩(sqlite), 사실 추출, 판정(jsonl) 캐시 |
| `src/ash_industry/memory/eval/judge.py` | memory | 회상 증거로 답 생성과 정답 판정(객관식은 기호 일치). 답하는 모델과 판정 모델을 따로 줄 수 있다 |
| `src/ash_industry/memory/eval/probe.py` | memory | LLM 호출 횟수 계측 |
| `src/ash_industry/memory/eval/adapters/locomo.py` | memory | LoCoMo 어댑터 |
| `src/ash_industry/memory/eval/adapters/longmemeval.py` | memory | LongMemEval 어댑터 |
| `src/ash_industry/memory/eval/adapters/personamem.py` | memory | PersonaMem-v2 text 어댑터(128k 이력, 객관식) |
| `src/ash_industry/memory/eval/adapters/minteval.py` | memory | MINT-Eval 어댑터(jsonl 로 바꾼 네 영역) |
| `scripts/experiments/memory_net_value.py` | scripts | Memory Tax 벤치마크 셋 비교 실험 |
| `src/ash_industry/memory/eval/datasets/` | memory | 기능별 평가 사례 jsonl |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_memory_eval_benchmark.py` |
| 단위 | `tests/unit/test_memory_eval_eval_cache.py` |
| 단위 | `tests/unit/test_memory_eval_faithfulness.py` |
| 단위 | `tests/unit/test_memory_eval_judge.py` |
| 단위 | `tests/unit/test_memory_eval_locomo.py` |
| 단위 | `tests/unit/test_memory_eval_longmemeval.py` |
| 단위 | `tests/unit/test_memory_eval_metrics.py` |
| 단위 | `tests/unit/test_memory_eval_minteval.py` |
| 단위 | `tests/unit/test_memory_eval_net_value.py` |
| 단위 | `tests/unit/test_memory_eval_personamem.py` |
| 단위 | `tests/unit/test_memory_eval_probe.py` |
| 단위 | `tests/unit/test_memory_eval_runner.py` |
| 단위 | `tests/unit/test_memory_eval_rag_baseline.py` |
| 단위 | `tests/unit/test_memory_eval_target.py` |
| 단위 | `tests/unit/test_memory_eval_turn_loss.py` |
| 통합 | `tests/integ/test_memory_eval.py` |

**제약과 미구현**: 벤치마크 원본 데이터는 레포 밖에 둔다. RAG 비교군은 논문의 BM25 와 재순위기를 빼고 임베딩 코사인만 본다. MINT-Eval 은 정답 맥락 라벨이 없어 증거 재현율을 내지 않는다. 추출기 캐시는 API 오류로 생긴 빈 결과도 캐시한다(`# ponytail`).

---

### migration: jarvis-agent 에서 옮기기

**설명**: 이름을 바꾸기 전(jarvis-agent)에 쌓인 상태를 새 이름으로 옮기는 스크립트. 기본은 계획만 출력하고 `--apply` 를 줘야 바꾼다. 단계마다 이미 끝났는지 보고 넘어가서 어디서 멈춰도 다시 돌리면 된다.

**입력과 결과**

| 단계 | 결과 | 두 번째 실행 |
|---|---|---|
| `home` | `~/.ash` 가 없을 때만 `~/.jarvis` 를 `~/.ash.migrating` 에 복사한 뒤 이름을 바꾼다 | 할 일 없음 |
| `env` | 새 저장소에 `.env` 가 없을 때만 옛 `.env` 의 `JARVIS_` 키, DSN, 경로, 서비스 주소를 바꿔 쓴다(권한 600, 내용은 출력하지 않음) | 할 일 없음 |
| `volumes` | 옛 스택이 떠 있으면 멈춘다. `jarvis_agent_{jarvis_data,postgres_data,mcp_data}` 를 새 프로젝트의 `{ash_data,postgres_data,mcp_data}` 로 복사한다. 새 볼륨에 이미 데이터가 있으면 건너뛴다 | 할 일 없음 |
| `postgres` | 새 스택의 postgres 만 띄운 상태에서 DB `jarvis` 를 `ash` 로, 역할 `jarvis` 를 `ash`(암호 `ash`)로, public 스키마의 `jarvis` 가 든 테이블, 인덱스, 시퀀스 이름을 바꾼다. 임시 역할 `ash_migrator` 는 지운다 | 할 일 없음 |

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `scripts/migrate_from_jarvis.py` | scripts | 순수 계산(`rename_env_text`, `relation_renames`, `volume_plan`), 파일 복사(`copy_home`, `copy_env`), docker 와 psql 호출(`DockerMigration`) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_migration_migrate_from_jarvis.py` |

**보안**: 명령은 리스트 인자로만 부른다. DB 에서 읽은 관계 이름은 `^[a-z_][a-z0-9_]{0,62}$` 일 때만 SQL 에 넣는다. `.env` 내용은 출력하지 않는다.

**제약과 미구현**: 데스크톱 앱의 설정 파일은 앱이 처음 뜰 때 스스로 옮긴다(`desktop`). HUD 의 접근 키 저장 이름이 바뀌어 처음 한 번 다시 넣는다. 녹음 문구 이름 `persona_jarvis` 는 `phrases.json` 에서 `persona_main` 으로 바꾼다.

---

### multi_agent: 멀티 에이전트 오케스트레이션

**설명**: `agents.agents_dir`(`~/.ash/agents/*.yaml`, Docker 는 프로필 디렉터리의 `team/agents/`)의 서브 에이전트를 노드로 감싸 supervisor, hierarchical, market, blackboard 패턴(과 그 파이프라인 합성)으로 일을 나눠 맡기고, `parent` 를 적은 정의는 최상위 에이전트의 기능 담당이 된다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/orchestrate <pattern> [--agents a,b] [--promote] <작업>` | 지정한 패턴으로 서브 에이전트를 조율한 결과 |
| `orchestrate` 도구 | 메인 LLM 이 고른 패턴과 참여 에이전트로 실행 |
| 서브 에이전트 위임 도구(`AgentNodeTool`) | LLM 이 tool_call 로 서브 에이전트 하나에 위임 |
| 정의의 `parent: <최상위 id>` | 그 에이전트의 기능 담당. 세션은 부모 세션마다 하나(`agent_<이름>__<부모 세션>`, `memory.stm: per_parent_session`)로 파생되고, 지시문 앞에 부모의 `persona`(어투)가 붙고, 모델은 부모의 `provider`, `model`(정의의 `model_override` 가 있으면 그것), 기억은 부모의 에이전트 id 로 읽고 쓰며(부모가 저장한 사실이 그대로 보인다), 도구는 메인 풀에 더해 최상위 에이전트 전용 풀(확장이 등록한 도구)에서도 고른다. 부모 정의는 `tools` 에 `agent_<이름>` 을 적어 맡긴다. |

**처리 흐름**: `orchestrate_cmd` 또는 `orchestrate_tool` 에서 `OrchestrationService` 로, `multi_agent_loader` 정의, `factory` 가 부모 범위를 물려받은 자식 세션 노드 생성, 토폴로지 조립, 오케스트레이터 dispatch, `blackboard` 와 작업 공유 메모리로 결과 전달 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/multi_agent/multi_agent_service.py` | core | 패턴 이름과 작업으로 조립해 실행하는 공통 뒷단 |
| `src/ash_industry/core/multi_agent/multi_agent_loader.py` | core | 에이전트 YAML 을 `AgentDefinition` 으로 |
| `src/ash_industry/core/multi_agent/multi_agent_protocol.py` | core | 노드, 토폴로지, 오케스트레이터 기반 클래스 |
| `src/ash_industry/core/multi_agent/factory.py` | core | 격리된 자식 세션 노드 생성과 `memory.stm` 수명 관리. `memory.ltm: false` 면 장기 기억을 읽지도 쓰지도 않는다. `parent` 필드 |
| `src/ash_industry/app/subagent_builder.py` | app | 정의를 세션으로. `parent` 가 있으면 어투, 모델, 기억 범위(`memory_agent`), 도구 풀 상속 |
| `src/ash_industry/core/multi_agent/node.py` | core | `AgentNode`, `LazyAgentNode` |
| `src/ash_industry/core/multi_agent/task.py` | core | 같은 입력이면 같은 `task_id` 인 `AgentTask`, `AgentResult` |
| `src/ash_industry/core/multi_agent/tool.py` | core | `AgentNodeTool` |
| `src/ash_industry/core/multi_agent/orchestrate_tool.py` | core | `orchestrate` 도구 |
| `src/ash_industry/core/multi_agent/blackboard.py` | core | 공유 블랙보드 저장소 |
| `src/ash_industry/core/multi_agent/orchestrators/orchestrator_base.py` | core | 오케스트레이터 공통 동작 |
| `src/ash_industry/core/multi_agent/orchestrators/supervisor.py` | core | supervisor 오케스트레이터 |
| `src/ash_industry/core/multi_agent/orchestrators/hierarchical.py` | core | hierarchical 오케스트레이터 |
| `src/ash_industry/core/multi_agent/orchestrators/market.py` | core | market 오케스트레이터 |
| `src/ash_industry/core/multi_agent/orchestrators/blackboard.py` | core | blackboard 오케스트레이터 |
| `src/ash_industry/core/multi_agent/orchestrators/pipeline.py` | core | 오케스트레이터 순차 합성 |
| `src/ash_industry/core/multi_agent/topologies/topology_base.py` | core | 토폴로지 공통 노드 관리 |
| `src/ash_industry/core/multi_agent/topologies/supervisor.py` | core | 1:N flat 토폴로지 |
| `src/ash_industry/core/multi_agent/topologies/hierarchical.py` | core | 레벨 트리 토폴로지 |
| `src/ash_industry/core/multi_agent/topologies/p2p.py` | core | full-mesh P2P 토폴로지 |
| `src/ash_industry/core/multi_agent/topologies/blackboard.py` | core | 블랙보드 토폴로지 |
| `src/ash_industry/core/slash/orchestrate_cmd.py` | core | `/orchestrate` 핸들러 |
| `src/ash_industry/app/subagent_builder.py` | app | 서브 에이전트 세션과 위임 도구 조립 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_multi_agent_blackboard.py` |
| 단위 | `tests/unit/test_multi_agent_factory.py` |
| 단위 | `tests/unit/test_multi_agent_market.py` |
| 단위 | `tests/unit/test_multi_agent_multi_agent_loader.py` |
| 단위 | `tests/unit/test_multi_agent_multi_agent_protocol.py` |
| 단위 | `tests/unit/test_multi_agent_multi_agent_service.py` |
| 단위 | `tests/unit/test_multi_agent_node.py` |
| 단위 | `tests/unit/test_multi_agent_orchestrate_cmd.py` |
| 단위 | `tests/unit/test_multi_agent_orchestrator_base.py` |
| 단위 | `tests/unit/test_multi_agent_orchestrators_blackboard.py` |
| 단위 | `tests/unit/test_multi_agent_orchestrators_hierarchical.py` |
| 단위 | `tests/unit/test_multi_agent_p2p.py` |
| 단위 | `tests/unit/test_multi_agent_pipeline.py` |
| 단위 | `tests/unit/test_multi_agent_subagent_builder.py` |
| 단위 | `tests/unit/test_multi_agent_task.py` |
| 단위 | `tests/unit/test_multi_agent_tool.py` |
| 단위 | `tests/unit/test_multi_agent_topologies_hierarchical.py` |
| 단위 | `tests/unit/test_multi_agent_topology_base.py` |
| 통합 | `tests/integ/test_multi_agent.py` |

**제약과 미구현**: 서브 에이전트가 하나도 없으면 `/orchestrate` 와 `orchestrate` 도구가 등록되지 않는다.

---

### notify: 외부 알림

**설명**: 먼저 건넨 말, 스케줄 결과, 화면이 소리 내어 읽은 말을 열린 화면 밖(슬랙, 디스코드 글 또는 음성 채널, iOS 홈 화면 웹앱 Web Push)으로도 보낸다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `proactive_message`, `reminder` 이벤트 | 설정된 채널마다 한 번 전송. 채널, 종류, id, 에이전트, 글, 10분 시각 버킷의 해시가 전송 키 |
| ws `voice_tts_request{source}`, `voice_spoken{phrase}` | 읽은 글을 `spoken` 으로 전송. 같은 세션의 같은 글은 10초 안에 한 번 |
| 전송 실패(네트워크 오류, 타임아웃, 5xx) | 0.5초, 1초 뒤 두 번 더 보낸다(`ASH_NOTIFY__RETRIES`). 그래도 실패면 로그 한 줄. 4xx 는 바로 로그 |
| 전송 성공 | 키를 `~/.ash/notify_sent.jsonl` 에 바로 적는다. 같은 키는 다시 보내지 않는다 |
| `GET /api/push/vapid` | VAPID 공개키 |
| `PUT /api/push/subscriptions`, `DELETE /api/push/subscriptions` | 구독 등록(endpoint 로 upsert), 해제 |

**처리 흐름**: `events` 에서 보낼 것만 골라 payload 로, `dedupe` 로 잠깐 사이 중복 제거, `slack`, `discord` 또는 `discord_voice`, `webpush` 로 fan out 하는 순. 채널마다 `delivery` 가 키를 만들어 `sent_store` 에 있으면 건너뛰고, 없으면 보내고 성공 직후 적는다. Web Push 는 구독마다 키를 따로 둔다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/notify/events.py` | core | 밖으로 보낼 이벤트 고르기와 payload 변환 |
| `src/ash_industry/core/notify/dedupe.py` | core | 짧은 시간 안 같은 말 한 번만 |
| `src/ash_industry/core/notify/delivery.py` | core | 전송 키(순수 함수), 같은 키 한 번만, 실패 backoff 재시도 |
| `src/ash_industry/core/notify/sent_store.py` | core | 보낸 키 jsonl 기록(상한 5000, TTL 7일, 두 배에 닿으면 압축) |
| `src/ash_industry/core/notify/webhook.py` | core | webhook 채널 공통 payload 해석과 POST |
| `src/ash_industry/core/notify/slack.py` | core | 슬랙 incoming webhook |
| `src/ash_industry/core/notify/discord.py` | core | 디스코드 webhook |
| `src/ash_industry/core/notify/discord_voice.py` | core | 디스코드 음성 채널에서 읽기, 없으면 글 |
| `src/ash_industry/core/notify/webpush.py` | core | Web Push 구독 저장과 전송 |
| `src/ash_industry/ui/web/router/push_router.py` | ui | Web Push REST |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_notify_dedupe.py` |
| 단위 | `tests/unit/test_notify_delivery.py` |
| 단위 | `tests/unit/test_notify_discord.py` |
| 단위 | `tests/unit/test_notify_discord_voice.py` |
| 단위 | `tests/unit/test_notify_events.py` |
| 단위 | `tests/unit/test_notify_notify.py` |
| 단위 | `tests/unit/test_notify_sent_store.py` |
| 단위 | `tests/unit/test_notify_slack.py` |
| 단위 | `tests/unit/test_notify_webpush.py` |
| 통합 | `tests/integ/test_notify.py` |
| 통합 | `tests/integ/test_crash_recovery.py`(보낸 뒤 키를 적기 전에 죽으면 한 번 더 보내고 그 뒤는 건너뛴다) |

**멱등**: 같은 payload 를 같은 채널에 두 번 보내도 한 번만 간다(키는 내용의 해시, 보낸 키는 jsonl). 재시도 중 프로세스가 죽어도 성공한 전송은 그 직후 적혀 다시 가지 않고, 못 보낸 전송은 적히지 않아 다음 호출이 다시 보낸다. 시계와 sleep 은 `Delivery` 생성자로 주입한다.

**제약과 미구현**: 전송 키에 10분 버킷이 들어 있어, id 없는 알림(`spoken`)이 버킷 경계를 넘어 다시 오면 두 번 간다. 디스코드 429 는 4xx 라 다시 보내지 않는다(`Retry-After` 미지원). 디스코드 음성 채널 읽기(`discord_voice`)에는 키와 재시도가 없고 실패하면 글로 넘긴다.

---

### openloop: 약속 추적(AGENDA)

**설명**: 매 요청 턴에 따로 도는 AGENDA 판단이 새 약속과 끝난 약속을 가려 저장하고, 열린 약속을 사고에 주입하며, Web HUD AGENDA 카드에 스케줄과 함께 보인다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 매 요청 턴 | 새 약속 저장(같은 약속은 병합, 기한 갱신), 끝났거나 취소된 약속 닫기, ws `agenda_changed` |
| `GET /api/agenda` | 스케줄, 열린 약속(20개까지), 최근 닫힌 약속 |
| `POST /api/openloops/{loop_id}` `{status}` | done, dismissed 로 닫기, open 으로 되살리기. 기한이 지난 약속은 되살리지 않음(409) |
| `/openloop`, `/openloop done <id>`, `/openloop dismiss <id>` | 나열, 완료, 무시 |

**처리 흐름**: `AgentSession._spawn_loop_judge` 에서 `judge` 로, `openloop_types` 의 같은 약속 판정과 병합, `openloop_store` (jsonl 또는 Postgres) 저장, 기한 지난 항목 만료, `agenda_router` 조회 순. 임베딩 판정에 쓴 벡터는 약속 레코드(`embedding`, `embedding_model`)에 함께 저장하고(jsonl 은 레코드 줄에, Postgres 는 `embedding DOUBLE PRECISION[]` 열에) 모델 이름이 같을 때만 다시 쓴다. 벡터가 없거나 다른 모델의 것인 약속은 후보가 될 때 한 번 임베딩해 채운다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/openloop/judge.py` | agent_layer | AGENDA 판단 LLM 호출 |
| `src/ash_industry/agent_layer/openloop/openloop_types.py` | agent_layer | 모델, 기한 해석, 같은 약속 판정, 병합, 만료 규칙 |
| `src/ash_industry/agent_layer/openloop/openloop_store.py` | agent_layer | 저장소 기본 클래스와 기한 지난 항목 닫기 |
| `src/ash_industry/agent_layer/openloop/jsonl_store.py` | agent_layer | JSONL append 저장소 |
| `src/ash_industry/agent_layer/openloop/postgres_store.py` | agent_layer | PostgreSQL 저장소 |
| `src/ash_industry/core/slash/openloop_cmd.py` | core | `/openloop` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_openloop_jsonl_store.py` |
| 단위 | `tests/unit/test_openloop_judge.py` |
| 단위 | `tests/unit/test_openloop_openloop_cmd.py` |
| 단위 | `tests/unit/test_openloop_openloop_store.py` |
| 단위 | `tests/unit/test_openloop_openloop_types.py` |
| 단위 | `tests/unit/test_openloop_postgres_store.py` |
| 통합 | `tests/integ/test_openloop.py` |

**제약과 미구현**: 임베딩 모델을 바꾸면 저장된 벡터는 버리고 후보가 될 때 다시 임베딩한다. 조회는 전부 읽어 고른다(`# ponytail`). 뜻이 멀게 바꾼 약속은 따로 쌓이고, 입력과 글자가 거의 겹치지 않는 새 약속은 저장하지 않는다. 약속 수정은 없다(`docs/view_spec.md`).

---

### pet: 데스크톱 펫

**설명**: 데스크톱 앱이 펫을 독(선반) 하나에 모아 띄운다. 독은 투명한 최상단 창(`/pet/dock.html`)이고 칸마다 펫 페이지(`/pet/index.html?embed=1`)를 iframe 으로 품는다. 칸을 위로 끌어 내면 그 에이전트는 독립 창(같은 펫 페이지, 260 x 330)이 되고, 독립 창을 선반 위에 끌어다 놓으면 다시 독으로 들어간다. `hud.js` 와 `sphere.js` 는 고정 id 하나에 묶인 싱글톤이라 한 페이지에 리액터 여럿을 못 그리므로 칸마다 iframe 이다. 펫 페이지는 HUD 의 `hud.js` 와 `sphere.js` 를 그대로 불러 그 에이전트의 색과 이름으로 같은 리액터(링, 눈금, 입자 구, 워드마크)를 작게 그린다(독 칸 96px, 독립 창 176px). 어느 에이전트가 펫을 갖는지는 `GET /api/agents` 의 `pet`(정의 파일 `pet`, 기본 true. main 은 항상)이 정하므로 프로필을 만들면 설정 없이 펫이 생긴다. 상태의 정본은 HUD 창이다. HUD 페이지가 에이전트 목록과 에이전트별 상태를 IPC 로 셸에 올리고 셸이 제 창에 나눠 넣는다. 지금 보는 에이전트는 리액터 상태, 열린 승인, 마지막 한 줄을 그대로 갖고, 다른 에이전트는 서버가 방송하는 것(`agent_activity` 로 일하는 중, `approval_waiting`, `background_tasks`, `session_message` 로 온 말)만 갖는다. 펫에서 누른 승인과 보낸 글은 어느 에이전트의 창인지 붙어 HUD 페이지에 돌아가 기존 WS 로 나간다. WS 연결 추가가 없다. 펫이 자체 WS 를 열면 접속 직후 쌓인 알림을 비워 주는 `notices.drain` 을 가로채고 승인은 그 세션 WS 에서만 답할 수 있어서다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 정의 파일 `pet: false` | 그 에이전트의 창을 띄우지 않는다. 비우면 켜짐. 바꾸면 백엔드를 다시 띄우고 HUD 를 새로 고친다(정의는 기동 때 한 번 읽는다) |
| SET 의 Desktop 카드 `펫` (`off`, `away`, `always`. 기본 `away`) | 모든 펫 창에. `away`: HUD 창이 포커스를 잃거나 숨으면 나타나고 포커스를 받으면 사라진다. `always`: 항상. `off`: 안 띄움 |
| 트레이 메뉴 `펫 보이기` / `펫 숨기기` | `off` 와 `away` 를 오간다 |
| 지금 보는 에이전트의 펫: 리액터 상태 변화(`idle`, `thinking`, `tool_running`, `listening`, `speaking`, `error`) | 링 발광, 눈금 스캔, 구체 회전과 물결이 HUD 와 똑같이 따라간다. 아래 상태 라벨 한 줄 |
| 다른 에이전트의 펫 | `agent_activity` 에 들어 있으면 `thinking`, 아니면 `idle` |
| HUD 에서 에이전트 전환 | 전환한 에이전트의 펫이 HUD 의 상태를 받고, 떠난 에이전트의 펫은 방송된 것만 받는다 |
| 지금 세션의 `approval_request` | 그 에이전트 펫의 구체 둘레가 accent 색으로 숨 쉬고 말풍선에 명령, `ALLOW`, `ALWAYS · 패턴`(서버 제안이 있을 때만), `DENY`. 누르면 HUD 의 `answerApproval` 이 `approval_response` 를 보낸다 |
| `approval_waiting`(지금 세션이 아닌 것) | 그 에이전트의 펫에 말풍선 `⚡ <에이전트> 승인 대기 N건 · 이동`. 누르면 HUD 가 그 세션으로 옮기고 그 승인이 펫에 뜬다 |
| 응답 끝, 🔔, 리마인더(HUD 캡션 `showLive` 에 머무는 시간이 있는 줄) | 지금 보는 에이전트의 펫 말풍선에 마지막 한 줄이 8초. 일하다가(`thinking`, `tool_running`) 쉬게 되면 링이 한 번 번쩍인다 |
| 다른 에이전트 세션에 온 말(`session_message`) | 그 에이전트의 펫 말풍선에 마지막 한 줄이 8초 |
| `background_tasks` | 그 작업 에이전트의 펫 상태 라벨 옆 `✦ N` |
| 가운데 원판 클릭, 응답 말풍선 클릭 | 한 줄 입력창. Enter 로 보내면 지금 보는 에이전트면 HUD 의 `sendUserText`(한가하면 대화에 먼저 붙고, 일하는 중이면 대기 말), 다른 에이전트면 HUD 가 그 에이전트로 전환하고 소켓이 열린 뒤 대기 말(`queued`)로 보낸다(서버가 `queue_delivered` 로 돌려줘 이력 뒤에 붙는다). Esc 로 닫음 |
| 가운데 원판 더블클릭 | HUD 창을 앞으로 |
| 독 칸의 구체를 40px 이상 끌기 | 독에서 빠져 독립 창이 되어 커서를 따라온다. 놓은 자리가 선반 위면 다시 독으로, 아니면 그 자리에 남고 `petDetached` 와 `petPositions[<에이전트>]` 저장 |
| 독 칸 클릭, 더블클릭 | 입력창, HUD 창 앞으로(독립 창의 원판과 같다) |
| 독 칸에 마우스 올림 | 칸이 1.22배로 커지고 이름이 보인다 |
| 선반 띠 드래그 | 독 이동. 멈추고 0.4초 뒤 `petDock` 저장. 저장된 자리가 없거나 어느 화면에도 없으면 주 화면 위 가운데, 메뉴 막대에 붙여서. 독 가운데가 화면 위 절반이면 선반이 창 위에 붙고 칸이 매달리며 말풍선이 아래로 간다(`dockSide`, 상태의 `side`). 칸이 늘고 줄면 왼쪽 위를 고정한 채 폭만 변한다 |
| 독립 창의 링이나 상태 줄 드래그 | 창 이동. 멈추고 0.4초 뒤 창 가운데가 선반 위면 다시 독으로, 아니면 `petPositions[<에이전트>]` 저장. 저장된 자리가 없거나 어느 화면에도 없으면 주 화면 오른쪽 아래에서 순서대로 왼쪽으로 나란히(왼쪽 끝을 넘으면 가장자리). 독도 같은 규칙으로 처음 자리를 잡는다 |
| HUD 창이 부팅 화면이거나 재연결 중 | 펫 창을 닫는다. 백엔드 페이지가 뜨면 다시 연다 |
| HUD 의 WS 가 끊김 | 상태 라벨 `OFFLINE`(회색), 구체는 `idle` |
| 움직임 줄이기 | 등장과 말풍선 전환이 즉시, 승인 펄스는 고정 테두리 |

**처리 흐름**: HUD 페이지의 `app/pet-bridge.js` 가 `loadAgents()`(`/api/agents`)로 목록을 받고, `ash:state`(hud.js), `ash:palette`(brand.js), `ash:approval`(approval.js), `ash:approval-waiting`(approval-wait.js), `ash:background-tasks`(task-stars.js), `ash:activity`(agents.js), `ash:session-message`(events.js), `ash:caption` 과 `ash:link`(shell.js) 를 모아 `{agents, states, connected}` 로 만들고 바뀐 때만 `ashDesktop.petState()` 로 올린다. `main.js` 는 보낸 창이 HUD 창일 때만 받아 `PetFleet.sync`(`pet_rules.fleetPlan` 이 `petDetached` 로 독에 둘 것과 독립 창을 가르고, 독립 창을 열고 닫고, 독 폭을 칸 수에 맞춤)와 `PetFleet.push`(독에는 독에 든 에이전트만, 독립 창에는 제 에이전트만)를 한다. 독 페이지 `dock.js` 는 칸(iframe)을 에이전트 순으로 두고 상태를 `postMessage` 로 내려 주며, 펫 페이지 `pet.js` 는 `HUD.setState`, `ash:palette` 디스패치, 말풍선 DOM 갱신(`textContent` 만)을 한다. 펫의 행동(`approve`, `always`, `deny`, `say`, `goto`, `open`)은 독립 창이면 `ashDesktop.petAction()` 으로, 칸이면 부모에 `postMessage` 로 올라가 독이 에이전트 id 를 붙여 올린다. `main.js` 는 `pet_rules.validAction` 으로 거르고 독립 창이면 창을 보고, 독이면 실려 온 id 가 독에 든 것일 때만 받아 HUD 창에 전달한다(`open` 은 셸이 직접 창을 앞으로). 끌어 내기는 독 페이지의 손잡이가 `petDrag(start, move, end)` 를 보내고(`pet_rules.validDrag`), `start` 에 `petDetached` 에 더해 동기화로 독립 창을 만들고 `move` 마다 커서로 옮기며(`PetWindow.dragTo`), `end` 에 커서가 선반 위면 `petDetached` 에서 빼 되돌리고 아니면 `settle` 로 자리를 저장한다. HUD 는 승인 답을 지금 보는 에이전트의 것만 받는다. 보이기는 순수 함수 `petVisible({mode, hudFocused, hudShown, backendOnline})` 이 정하고 HUD 창의 focus, blur, show, hide, minimize, restore 때마다 다시 적용한다. 펫 창은 보여도 포커스를 가져오지 않는다(`showInactive`).

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/agent_registry.py`, `app/agent_profile.py`, `ui/web/router/agent_router.py` | app, ui | 정의 파일 `pet` → `AgentProfile.pet` → `/api/agents` 의 `pet` |
| `desktop/pet_fleet.js` | desktop | `PetFleet`: 독 하나와 독립 `PetWindow` 들. 목록과 `petDetached` 에 맞춰 열고 닫기, 상태 나눠 넣기, 창으로 에이전트 찾기, 선반 위 판정, 끌기 |
| `desktop/pet_dock.js` | desktop | `PetDock`(`PetWindow` 상속): 독 창, 칸 수에 맞춘 폭 |
| `desktop/pet_window.js` | desktop | `PetWindow`: 투명 최상단 창 하나, 자리 복원, 커서 따라 옮기기, 끌기 뒤 자리 알림, 보이기 적용, 상태 전달 |
| `desktop/pet_rules.js` | desktop | 순수 규칙: 보이기 판정, 순번 자리 보정, 독 크기와 자리, 선반이 붙는 쪽, 독과 독립 창 계획, 행동과 끌기 검증, 선반 위 판정 |
| `desktop/main.js` | desktop | 펫 묶음 동기화, IPC 중계(상태는 HUD 창만, 행동은 펫 창과 독만, 끌기는 독만), 재도킹과 자리 저장, 트레이 토글, 설정 변경 반영 |
| `desktop/preload.js` | desktop | `petState`, `onPetAction`(HUD 쪽), `petAction`, `onPetState`(펫과 독 쪽), `petDrag`(독 쪽) |
| `desktop/desktop_settings.js` | desktop | `pet`, `petPositions`, `petDock`, `petDetached` 검증 |
| `src/ash_industry/ui/web/static/pet/dock.html`, `dock.css`, `dock.js` | ui | 독 페이지: 유리 선반, 칸(iframe)과 확대, 손잡이(클릭, 더블클릭, 끌기), 상태 내려 주기와 행동 올리기 |
| `src/ash_industry/ui/web/static/pet/index.html` | ui | 리액터 마크업(HUD 와 같은 id), 말풍선, 승인 버튼, 입력창 |
| `src/ash_industry/ui/web/static/pet/pet.css` | ui | 투명 배경, 리액터 치수(styles.css 의 리액터 규칙을 옮겨 적음), 말풍선, 승인 펄스, 번쩍임, 등장 |
| `src/ash_industry/ui/web/static/pet/pet.js` | ui | 상태 수신과 렌더, 말풍선 우선순위와 타이머, 버튼과 입력을 행동으로. 칸 안(`embed`)이면 부모와 `postMessage` |
| `src/ash_industry/ui/web/static/app/pet-bridge.js` | ui | 에이전트 목록과 에이전트별 상태 수집과 전송, 펫 행동 실행(다른 에이전트의 글은 전환 뒤 전송). 브리지가 없으면 아무것도 안 함 |
| `app/session.js` | ui | `switchAgent` 를 내보낸다 |
| `hud.js`, `app/approval.js`, `app/approval-wait.js`, `app/task-stars.js`, `app/shell.js` | ui | 각자의 상태 변화를 `ash:*` 이벤트로 알린다. `approval.js` 는 `answerApproval` 을 내보낸다 |
| `app/settings.js` | ui | Desktop 카드에 `펫` 선택 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_agent_registry_agent_registry.py` (`pet` 기본 켜짐, 정의 파일로 끄기) |
| 단위 | `desktop/test/pet_rules.test.js` (`npm test`. 보이기 세 모드, 순번 자리 보정, 독 크기와 자리, 선반이 붙는 쪽, 독과 독립 창 계획, 행동과 끌기 검증, 선반 위 판정) |
| 단위 | `desktop/test/desktop_settings.test.js` 의 `pet`, `petPositions`, `petDock`, `petDetached` 케이스 |
| 통합 | `tests/integ/test_agent_registry.py` (`/api/agents` 에 `pet`) |
| 통합 | 없음. 창, 투명 렌더, 전체 화면 위 표시는 손으로 확인한다 |

**제약과 미구현**: 독의 칸은 iframe 하나에 WebGL 컨텍스트 하나라 에이전트가 많으면 GPU 를 그만큼 쓴다(브라우저 한도 16). 독 칸의 워드마크는 작아 읽기 어렵고 올렸을 때 이름 라벨로 보인다. 끌어 내는 동안 독 칸은 흐려지고 독립 창이 커서를 따른다. 다른 에이전트의 펫은 승인 버튼이 없다(승인은 그 세션에 붙은 WS 만 답할 수 있어 `이동` 으로 간다). 다른 에이전트 펫에서 보낸 글은 HUD 를 그 에이전트로 전환한다. 에이전트 목록은 HUD 가 `/api/agents` 를 받아야 오므로 접근 키 전이거나 백엔드가 목록을 못 주면 펫이 없다. 투명 창의 빈 자리도 클릭을 먹는다. 창을 구체와 말풍선 크기(260 x 330)로 좁게 둔다(`# ponytail`, 통과 클릭이 필요해지면 `setIgnoreMouseEvents` 와 마우스 추적). 브라우저에서 `/pet/index.html` 을 열면 그림만 보이고 상태는 오지 않는다. 픽셀 스킨과 커스텀 스프라이트는 없다. 펫 창도 WebGL 입자 구를 따로 그리므로 창이 둘일 때 GPU 를 두 배 쓴다. nginx 는 `/pet/` 디렉토리 요청을 HUD 의 `index.html` 로 돌리므로 셸은 파일 이름까지 적어 연다.

---

### plugins: 플러그인 훅

**설명**: 디렉터리의 `.py` 파일에서 플러그인 클래스를 찾아 `before_agent_start`, `before_tool_call`, `after_tool_call`, `on_message_end`, `transform_context` 훅을 오류 격리와 체인 적용으로 실행한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `~/.ash/plugins/*.py` | 등록된 플러그인 훅이 턴과 도구 호출 앞뒤에서 돈다 |
| `plugin.watch_files=true` 일 때 도구, 스킬, 플러그인 파일 변경 | 바뀐 디렉터리만 다시 읽는다. 같은 이름은 덮어써 하나로 남는다 |

**처리 흐름**: `plugins_loader` 에서 `PluginRunner` 등록으로, `AgentSession` 이 훅 시점마다 `runner.emit_*` 순. 파일 감시는 `InfraBuilder.build_extension_watcher` 가 만들고 Web 기동(`web_lifecycle`)이 켠다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/plugins/plugins_protocol.py` | core | `AshPlugin` 기반 클래스와 `HookResult` |
| `src/ash_industry/core/plugins/plugins_loader.py` | core | 디렉터리에서 플러그인 클래스 찾기 |
| `src/ash_industry/core/plugins/runner.py` | core | 훅 실행(오류 격리, 체인) |
| `src/ash_industry/app/extension_watcher.py` | app | 확장 디렉터리 감시와 바뀐 디렉터리만 다시 읽기 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_plugins_extension_watcher.py` |
| 단위 | `tests/unit/test_plugins_plugins_loader.py` |
| 단위 | `tests/unit/test_plugins_plugins_protocol.py` |
| 단위 | `tests/unit/test_plugins_runner.py` |
| 통합 | `tests/integ/test_tools.py`(파일 감시로 도구 싣기). 플러그인 파일을 두고 앱을 띄우는 시나리오는 아직 없다 |

**제약과 미구현**: 파일을 지운 도구와 스킬은 재시작 전까지 남고, 기동 뒤에 만든 디렉터리는 감시하지 않는다(`# ponytail`).

---

### policy: 보안 파이프라인과 접근 키

**설명**: 모든 입력을 검증, 인증, 정책, 샌드박스 4단계로 통과시키고, 사용자별 rate limit 을 건다. Web HUD 는 `ASH_SECURITY__API_KEYS` 가 있으면 `/api/*` 와 `/ws` 에 키를 요구한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 사용자 입력 | 길이, 금지 패턴 검증과 정규화, 인증 컨텍스트, 정책 결과, 위험 명령 차단 |
| `/api/*` 요청 | 키가 없거나 틀리면 401 |
| `/ws?token=` | 키가 틀리면 close `4401` |

**처리 흐름**: `AgentSession._prompt` 에서 `SecurityPipeline.run` 으로, `validator`, `authenticator`, `policy`, `sandbox` 순. Web 은 `server` 미들웨어와 `ws_router` 에서 `web_auth` 로 사용자를 찾는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/policy/pipeline.py` | core | 4단계 파이프라인 타입, 예외, 단계 기반 클래스 |
| `src/ash_industry/core/policy/validator.py` | core | 입력 검증기 |
| `src/ash_industry/core/policy/authenticator.py` | core | 익명 통과, API key 인증기 |
| `src/ash_industry/core/policy/policy.py` | core | 전부 허용, 역할 기반 정책 엔진 |
| `src/ash_industry/core/policy/sandbox.py` | core | 위험 명령 차단과 승인 흐름 |
| `src/ash_industry/ui/web/web_auth.py` | ui | Bearer 헤더와 `token` 쿼리로 사용자 찾기 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_policy_app_services.py` |
| 단위 | `tests/unit/test_policy_authenticator.py` |
| 단위 | `tests/unit/test_policy_pipeline.py` |
| 단위 | `tests/unit/test_policy_policy.py` |
| 단위 | `tests/unit/test_policy_sandbox.py` |
| 단위 | `tests/unit/test_policy_validator.py` |
| 단위 | `tests/unit/test_policy_web_auth.py` |
| 통합 | `tests/integ/test_policy.py` |

**제약과 미구현**: 정적 셸(`/`, js, css)은 키 없이 항상 열려 있다(`docs/api_spec.md`). 위험 명령은 `command` 인자만 보고 파일 내용은 보지 않는다.

---

### proactive: 먼저 말 걸기

**설명**: 요청 없이 트리거(주기, 유휴, 외부 이벤트)가 깨울 때 활성 세션을 성찰시켜 말할지 정하고, 오래 걸리는 요청의 선응답과 뒤로 넘기기는 `turn_detach` 가 맡는다. 먼저 건넨 말에 대한 사용자의 다음 말을 반응으로 읽어 발화 임계치를 조정한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 조용히 있으라는 말을 들은 동안(`voice` 기능의 조용히 상태) | 성찰하지 않는다. 외부 이벤트는 inbox 에 남아 풀린 뒤에 본다 |
| 트리거 깨움 | ws `proactive_message{kind:"proactive"}`, 세션 기록에 assistant 메시지 |
| 오래 걸리는 요청 | `turn_detach` 참고. 끝난 답은 `proactive_message{kind:"answer"}` |
| 먼저 건넨 말 뒤의 첫 `user_message` | accept, dismiss, 약한 무시로 학습 |
| 먼저 건넨 말에 답 없이 `ASH_PROACTIVE__AWAITING_EXPIRE_SEC`(기본 1800초) 경과 | 답 대기를 풀어 그 세션이 다시 먼저 말할 수 있다(그동안의 외부 이벤트가 막히지 않게) |
| ws `proactive_feedback{id, accepted}` | 수락, 무시 학습(연결당 같은 `id` 한 번) |
| `~/.ash/proactive_preferences.md`(`proactive.preferences_path`) | 사용자가 글로 쓰는 먼저 말하기 기준(알려 줄 주제, 말라는 주제, 시간대, 표현). 성찰마다 다시 읽어(4000자까지) 프롬프트 `[사용자 선호]` 에 넣고 판단 기준보다 앞선다. 템플릿을 고쳐 자리가 없으면 끝에 덧붙인다 |
| 성찰의 `outcome`(`no_change`, `progress`, `done`, `blocked`, `needs_attention`) | 약속과 맡긴 일의 상태. 말하지 않아도(silent, 임계치 미달, 되풀이) 결정 기록에 남고, `blocked` 와 `needs_attention` 은 AGENDA 의 Attention 에 에이전트마다 최신 하나씩 보인다(`GET /api/agenda` 의 `attention`) |
| `proactive.quiet_hours`(`"22:00-08:00"`, 기본 없음), `proactive.daily_cap`(에이전트별, 기본 0 없음) | 모델 밖에서 정책이 센다. 조용한 시간이나 상한에 걸리면 `quiet hours`, `daily cap` 으로 침묵하고 꺼낸 외부 이벤트는 inbox 에 되돌려 뒤에 다시 본다. 화면에 못 나간 말은 하루 수에서 뺀다. 상한은 그 에이전트의 세션이 함께 센다 |

**처리 흐름**: `daemon` 이 `triggers` 를 기다려 `AgentSession.reflect` 로, `situation_facts` 가 약속과 외부 이벤트마다 남은 시간과 처리 신호를 계산해 요청에 붙이고, 성찰 사고, `ProactivityCore` 의 `policy` 게이팅, `_emit_proactive`, `feedback` 학습 순. `_emit_proactive` 가 답하는 중이나 Focus 중이라 🔔 를 버리면 `policy.withdraw` 가 쿨다운과 응답 대기를 통과 전으로 되돌려, 버린 말은 무시로 세지 않는다. 요청 시점에는 `ProactivityCore.plan_request` 가 사고가 미리 본 계획만 알려 주고, 실행은 `TurnDetach` 가 한다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/proactive/daemon.py` | core | 백그라운드 성찰 루프 |
| `src/ash_industry/core/proactive/triggers.py` | core | 주기, 유휴, 외부, 합성 트리거 |
| `src/ash_industry/core/proactive/policy.py` | core | Dual-Channel 계획과 자율 발화 게이팅 |
| `src/ash_industry/core/proactive/proactive_core.py` | core | 정책, push 조율, 요청 계획(`plan_request`) |
| `src/ash_industry/core/proactive/proactive_types.py` | core | 발화 메시지, 응답 계획, 게이팅 판정(판정 때 본 확신도와 임계치 포함) |
| `src/ash_industry/core/session.py` | core | 성찰마다 판정 한 줄을 결정 기록(`decision_log`)에 남긴다: 말했는가, 이유(사고 실패, 되풀이, 바뀐 것 없음, 임계치 미달, 쿨다운, 통과), 확신도, 임계치, 꺼낸 외부 이벤트 수 |
| `src/ash_industry/core/proactive/feedback.py` | core | 수락, 무시, 무응답 누적과 임계치 조정 |
| `src/ash_industry/core/proactive/quiet_rules.py` | core | 순수 규칙: 조용한 시간 창 해석과 판정, 에이전트별 하루 발화 상한(`DailyCap`) |
| `src/ash_industry/agent_layer/thought/prompt.py` | agent_layer | 성찰 템플릿의 `{{preferences}}` 와 `outcome` 설명, `read_preferences` |
| `src/ash_industry/ui/web/router/agenda_router.py`, `static/app/agenda.js` | ui | `attention_items`(순수 함수)와 AGENDA 의 Attention 목록 |
| `src/ash_industry/core/proactive/situation_facts.py` | core | 약속과 이벤트 글에서 남은 시간, 처리 신호 계산(정규식, 순수 함수) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_proactive_daemon.py` |
| 단위 | `tests/unit/test_proactive_feedback.py` |
| 단위 | `tests/unit/test_proactive_policy.py`(조용한 시간, 하루 상한, 되돌린 말은 세지 않음 포함) |
| 단위 | `tests/unit/test_proactive_quiet_rules.py` |
| 단위 | `tests/unit/test_openloop_agenda_router.py` |
| 단위 | `tests/unit/test_proactive_proactive_core.py` |
| 단위 | `tests/unit/test_proactive_situation_facts.py` |
| 단위 | `tests/unit/test_proactive_triggers.py` |
| 통합 | `tests/integ/test_proactive.py` |
| e2e | `scripts/e2e/hud_flow.py`(스크립트 프로바이더 `scripts/e2e/launch_hud.py`). 약속을 말하면 AGENDA 에 열리고, 2초 주기 성찰이 🔔 로 먼저 말하고, 다음 말 "아니오" 가 무시 피드백(`proactive_ack`)으로 남고, 그 뒤 성찰은 💭 만 남기고 🔔 를 되풀이하지 않는다. 승인 규칙은 `approvals/<agent>.yaml` 에 남는 것까지 본다 |

**제약과 미구현**: 🔔 가 되풀이인지 볼 때 마지막 답 하나만 본다(`# ponytail`). 같은 대상의 이벤트(초대와 수락)를 잇지 않고 줄마다 사실을 따로 계산한다. 시각은 "10:30", "오후 2시", "9시 반", 날짜는 "2026-01-02", "1월 3일", "오늘/내일" 만 읽고 영문 날짜는 모름으로 둔다. e2e 는 성찰 프레임을 스크립트로 고정하므로 사고 모델의 판단 품질은 재지 않는다(`ash_industry.core.proactive.eval` 이 잰다).

---

### proactive_eval: proactive 평가

**설명**: "이 상황에서 먼저 말해야 했나"를 jsonl 사례로 적어, 사례마다 새 정책과 고정 시계로 판정하고 지표로 요약한다. 사례에는 3단 라벨(`must`, `can`, `must_not`)을 달 수 있고, recall 은 must 에서, 오경보는 must_not 에서만, AUC 는 must 대 must_not 을 사고 프레임의 확신도로 잰다. 먼저 건넨 말은 블라인드 판정자가 누출 라벨(인사뿐, 답 재진술, 분석문 누출, 구체 알림, 불명)과 근거 구간으로 분류한다(평가 전용).

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `uv run python -m ash_industry.core.proactive.eval [--suite S] [--engine none\|llm] [--json] [-v]` | 스위트별 판정 지표. `--engine none` 이면 정책만, `llm` 이면 사고 엔진까지 |
| `uv run python -m scripts.experiments.proactivebench_vertex --model M [--limit N] [--seed S]` | ProactiveBench 시험 세트 점수(스코어카드 Proactivity 꼭짓점). `run_vertex()` 가 `{score, n, raw, detail, errors}` 를 돌려주고 CLI 는 출력만 한다. 같은 (모델, 프롬프트)는 `~/.ash/benchmarks/proactivebench/cache/` 를 읽어 다시 부르지 않는다 |

**처리 흐름**: `__main__` 에서 `eval_schema` 로 사례 로드, `runner` 가 사례마다 정책을 새로 만들어 판정, 지표 집계 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/proactive/eval/__main__.py` | core | 평가 CLI |
| `src/ash_industry/core/proactive/eval/eval_schema.py` | core | 사례 형식 |
| `src/ash_industry/core/proactive/eval/runner.py` | core | 판정과 지표 요약. `facts_now` 를 주면 상황에 계산한 사실을 붙인다 |
| `src/ash_industry/core/proactive/eval/label_metrics.py` | core | 3단 라벨의 recall, 오경보, AUC |
| `src/ash_industry/core/proactive/eval/utterance_judge.py` | core | 🔔 누출 판정자(pydantic 스키마, 근거 구간 확인, 라벨별 일치율) |
| `src/ash_industry/core/proactive/eval/datasets/` | core | `policy`, `situation`(개발용, 3단 라벨) 사례 jsonl |
| `scripts/experiments/datasets/situation_test.jsonl` | scripts | 시험용 사례(블라인드, 3단 라벨) |
| `scripts/experiments/datasets/situation_label_review.csv` | scripts | 3단 라벨 사람 검수 시트 |
| `scripts/experiments/datasets/utterance_label_review.csv` | scripts | 🔔 누출 라벨 사람 검수 시트(실제 발화 30건) |
| `scripts/experiments/datasets/utterance_label_synthetic.csv` | scripts | 사람이 라벨마다 쓴 발화 예시. 실제 발화는 7할이 concrete_notice 라 다른 라벨의 일치율을 여기서 따로 잰다 |
| `scripts/experiments/proactive_decision_first.py` | scripts | 성찰 순서, 앵커, 사실 계산 비교 실험 |
| `src/ash_industry/core/proactive/eval/proactivebench.py` | core | ProactiveBench 사건을 성찰 요청(외부 이벤트)과 3단 라벨로 바꾸고, (장면 종류, 라벨) 층화 표본과 꼭짓점 점수를 계산한다 |
| `scripts/experiments/proactivebench_vertex.py` | scripts | 시험 세트 받기(없을 때만), decision model 없는 기본 구성(`build("no_decision")`, 임계치 `ProactiveConfig().confidence_threshold`)으로 실행, 캐시, 채점 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_proactive_eval_eval_schema.py` |
| 단위 | `tests/unit/test_proactive_eval_label_metrics.py` |
| 단위 | `tests/unit/test_proactive_eval_main.py` |
| 단위 | `tests/unit/test_proactive_eval_runner.py` |
| 단위 | `tests/unit/test_proactive_eval_utterance_judge.py` |
| 단위 | `tests/unit/test_scorecard_proactivebench.py` |
| 통합 | 없음. 평가 도구 자체라 CLI 를 끝까지 돌리는 테스트를 두지 않았다 |

**제약과 미구현**: 3단 라벨과 🔔 누출 라벨은 블라인드 에이전트와 LLM 판정자가 단 초안이다. 사람 검수 시트가 채워지기 전까지 판정자 수치는 "검증 전" 이다.

**ProactiveBench 시험 세트**: thunlp/ProactiveAgent(Apache-2.0) `dataset/test_data/` 의 12 개 흐름, 233 사건(코딩 6, 글쓰기 6. 일상은 학습 세트에만 있다)을 `~/.ash/benchmarks/proactivebench/test_data/` 에 받는다. 사건 하나를 그 흐름 처음부터 그 사건까지의 영문 이벤트 로그(지금 기준 몇 초 전)로 바꿔 `external_events` 에 넣고, 최근 대화와 열린 약속은 비운다. 라벨 대응은 다음과 같다.

| 원래 라벨 | 3단 라벨 | 이유 |
|---|---|---|
| `task_status` 참 | must | 사람이 도움이 필요하다고 보고 제안을 받아들였다 |
| `task_status` 거짓, `candidate_task` 있음 | must_not | 사람 셋이 제안을 보고 모두 거절했다 |
| `task_status` 거짓, `candidate_task` 비었음 | can | 사람 판정이 없는 사건이다. 점수에서 뺀다 |

표본은 must 와 must_not 사건(132 건)에서만 (장면 종류, 라벨) 층에 비례해 최대 100 건을 seed 로 고른다. 점수는 (must recall + (1 − must_not 오경보율)) / 2 × 100 이고, 실패한 문항은 오답(must 는 침묵, must_not 은 발화)으로 센다. 공식 채점은 공개되지 않은 보상 모델이 제안마다 수락을 판정하지만, 여기서는 사람 라벨로 말할지만 잰다. 제안 내용의 질은 재지 않는다. 보상 모델 시험 데이터(`rm_test.jsonl`)는 라벨 뜻이 달라 쓰지 않는다.

**임계치 보정**: 확신도의 눈금이 모델마다 달라(gpt-4o-mini 는 가장 높아도 0.8) 운영 기본 0.85 로 고정하면 판단력이 아니라 눈금이 맞는지를 재게 된다. 그래서 시험 표본에 들지 않은 나머지 must, must_not 사건(32 건)을 보정 분할로 돌려, `SWEEP` 임계치 가운데 recall 빼기 오경보가 가장 큰 값(같으면 높은 쪽)을 그 모델의 임계치로 정하고 시험 표본 100 건에 적용한다. 보정 분할에 두 라벨이 다 없으면 0.85 를 쓴다. `detail.calibration` 에 보정 분할 크기와 규칙, `detail.fixed_threshold` 에 0.85 로 잰 점수를 함께 남긴다.

---

### procedures: 절차 학습

**설명**: 같은 작업 종류로 성공한 턴 일화가 쌓이면 (에이전트, 작업 종류)당 절차 파일 하나로 증류하고 다음 세대는 그 파일의 개정 초안으로 붙인다. 실패한 턴 일화는 유휴 통합 때 reflector LLM 이 범위 하나로 분류해 절차 개정 초안이나 작업 패턴 초안을 내고, 코드 거름망을 통과한 것만 초안으로 남긴다. 승인된 절차는 LLM 도구와 슬래시 스킬로 노출한다. 설계는 EMMA(Niu et al., 2026, https://arxiv.org/abs/2610.35966)의 bounded growth 와 scoped, guarded update 를 옮겼다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/procedures` | 명령을 친 에이전트의 절차와 초안 목록. 개정 초안과 작업 패턴 초안은 상태 옆에 적는다 |
| `/procedures learn [session_id]` | 세션에서 절차 초안 학습(같은 출처는 한 번만). 절차는 명령을 친 에이전트의 것이 된다 |
| `/procedures approve <name>` | 초안은 승인(도구와 스킬로 등록), 개정 초안이 있으면 본문을 개정으로 교체하고 도구를 다시 올린다, 작업 패턴 초안은 그 에이전트의 작업 패턴(`task_pattern`)으로 옮기고 파일을 지운다 |
| `/procedures reject <name>`, `show <name>` | 개정 초안이 있으면 개정만 버리고(그 세대는 검토한 것으로 남는다), 없으면 삭제. `show` 는 본문과 개정 초안을 함께 보인다 |
| 공고화(세션 종료, 유휴 틱) | 옛 세대 파일 수렴, 성공 3회마다 한 세대 증류, 실패 반성(틱당 2묶음) |

**처리 흐름**: 공고화의 refiner 콜백(`ProcedureLearner.refine`)이 `converge` 로 옛 파일을 모으고, `refine.candidates` 의 성공 묶음을 `distill` (LLM) 로 증류해 `procedures_store` 에 쓰고, `refine.failures` 의 실패 묶음을 `reflect` (LLM 1회, 거부되면 한 번 더) 에 보여 `update_guard` 를 통과한 제안만 초안으로 쓴다. 승인 시 `tool` 이 도구와 스킬로 등록, 실행 계획은 `plan` 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/procedures/detect.py` | core | 성공한 다단계 작업 구간 찾기 |
| `src/ash_industry/core/procedures/distill.py` | core | 구간을 절차 초안으로 증류 |
| `src/ash_industry/core/procedures/learner.py` | core | 증류 결과와 반성 결과를 초안이나 개정으로 저장, 에이전트당 상한, 틱당 반성 상한 |
| `src/ash_industry/core/procedures/converge.py` | core | 옛 세대 파일을 (에이전트, 작업 종류)당 하나로 모으는 계획(순수) |
| `src/ash_industry/core/procedures/reflect.py` | core | 실패 묶음을 reflector 프롬프트로, 출력은 pydantic `Reflection`(scope, action, 내용) |
| `src/ash_industry/core/procedures/update_guard.py` | core | 범위-행동 일치, 정답과 원문 누출, 크기, 상한 거름망(순수) |
| `src/ash_industry/core/procedures/plan.py` | core | 실행 계획 읽기, 검사, 채우기 |
| `src/ash_industry/core/procedures/procedures_store.py` | core | `~/.ash/procedures/<name>.md` 저장소, 개정 승인, 보관 |
| `src/ash_industry/core/procedures/tool.py` | core | 승인된 절차를 도구와 스킬로 노출 |
| `src/ash_industry/core/slash/procedures_cmd.py` | core | `/procedures` 핸들러 |
| `src/ash_industry/memory/long_term/refine.py` | memory | 턴 일화에서 성공 후보와 반성할 실패 묶음 고르기, 잇단 거부 세기 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_procedures_converge.py` |
| 단위 | `tests/unit/test_procedures_detect.py` |
| 단위 | `tests/unit/test_procedures_distill.py` |
| 단위 | `tests/unit/test_procedures_learner.py` |
| 단위 | `tests/unit/test_procedures_procedures_cmd.py` |
| 단위 | `tests/unit/test_procedures_procedures_store.py` |
| 단위 | `tests/unit/test_procedures_reflect.py` |
| 단위 | `tests/unit/test_procedures_refine.py` |
| 단위 | `tests/unit/test_procedures_tool.py` |
| 단위 | `tests/unit/test_procedures_update_guard.py` |
| 통합 | `tests/integ/test_procedures.py` |

**에이전트 범위**: 승인된 절차는 그 절차를 배운 에이전트에게만 `procedure_<name>` 도구, `/<name>` 스킬, 기억의 절차 블록으로 보인다. `memory.read` 정책과 상관없다. 에이전트가 적히지 않은 예전 절차는 main 의 것으로 본다. 서브 에이전트와 스케줄 작업도 같은 규칙을 따른다.

**멱등**: 출처 `edm:<에이전트>:<작업 종류>` 가 자연 키라 같은 (에이전트, 작업 종류)는 파일 하나이고, 이미 다룬 세대(`generation`, 대기 중인 개정 포함)는 LLM 을 부르지 않는다. 반성한 실패 일화에는 `reflected` 표시가 남아 다시 반성하지 않는다. 옛 출처 `edm:<에이전트>:<작업 종류>:<세대>` 파일은 통합 때 하나로 모으고 밀려난 파일은 `~/.ash/procedures/.archive/` 로 옮긴다(지우지 않는다). 다 모은 저장소에서는 아무것도 바꾸지 않는다.

**제약과 미구현**: EMMA 의 routing, missing_capability 범위(컨트롤러 기억, 새 에이전트 생성)와 에이전트 프롬프트 자동 수정은 없다. agent_behavior 는 프롬프트 대신 작업 패턴 초안으로 간다. 실패 신호는 도구나 모델 오류와 사용자의 교정(`thought` 의 `correction` 분류)뿐이라, 사용자가 말없이 넘어간 틀린 답은 실패로 남지 않는다. 같은 작업 종류의 반성이 두 번 잇달아 거부되면 그 종류는 새 성공이 올 때까지 반성하지 않는다. 개정 초안 칸은 하나라 새 개정이 옛 개정을 덮는다. 세션 구간 학습(`/procedures learn`)은 여전히 구간마다 파일이다.

---

### release: 브랜치와 릴리즈

**설명**: 공개 저장소의 브랜치는 `main` 하나다. `main` 에 커밋이 들어오면 워크플로가 지난 태그 뒤 커밋 제목으로 다음 버전을 정해 릴리즈한다. 릴리즈, 데스크톱 빌드, 문서 사이트 워크플로는 이 저장소(`ash-hun/Ash-Industry`)에서만 돌고, 포크나 다른 저장소에서는 건너뛴다. 버전은 `pyproject.toml` 한 곳이 정본이고, CLI(`--version`)와 `GET /api/health` 는 설치된 패키지 버전을 읽는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `main` push | 다음 버전이 있으면 `pyproject.toml`, `uv.lock`, `desktop/package.json`, `desktop/package-lock.json` 을 올린 `Release: vX.Y.Z` 커밋, `vX.Y.Z` 태그, GitHub Release(커밋 제목 목록), 그 Release 에 데스크톱 dmg 와 zip |
| 커밋 제목 머리말 | `Feat` 은 minor, `Fix`, `Refactor` 같은 나머지와 머리말 없는 제목은 patch, `Feat!:` 처럼 `!` 나 `BREAKING CHANGE` 는 major. `Docs`, `Test`, `Chore`, `CI`, `Style`, `Build`, `Release` 만 있으면 릴리즈하지 않는다. 대소문자는 가리지 않는다 |
| `scripts/release_version.py plan [--since <태그>]` | 다음 버전. 올릴 게 없으면 빈 줄 |
| `scripts/release_version.py apply <버전>` | 버전 파일을 그 버전으로 맞추고 바뀐 파일을 출력. 이미 그 버전이면 아무 파일도 쓰지 않는다 |

**처리 흐름**: `release.yml` 에서 `git describe` 로 지난 태그를 찾고, `release_version.plan` 이 그 뒤 커밋 제목(머지 커밋 제외)으로 버전을 정하고, `apply`, 커밋, 태그, push, `gh release create`, `desktop.yml` 호출 순. 새 커밋이 없으면 올릴 버전이 없어 아무것도 하지 않는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `scripts/release_version.py` | scripts | 커밋 제목에서 다음 버전 계산, 버전 파일 맞추기 |
| `.github/workflows/release.yml` | ci | main push 에서 버전, 태그, Release, 데스크톱 빌드 호출 |
| `.github/workflows/ci.yml` | ci | develop, main push 와 모든 PR 에서 검사 |
| `src/ash_industry/common/app_version.py` | common | 설치된 패키지 버전(CLI `--version`, `GET /api/health`) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_release_release_version.py` |
| 단위 | `tests/unit/test_common_app_version.py` |
| 통합 | 없음. 워크플로는 첫 릴리즈에서 확인한다. 버전 응답은 `tests/integ/test_settings.py` 가 본다 |

**제약과 미구현**: 문서 사이트는 `main` push 때 `website/` 가 바뀌었을 때만 배포한다. 릴리즈 커밋은 `GITHUB_TOKEN` 으로 올려 그 push 에서는 CI 가 다시 돌지 않는다.

---

### scheduler: 스케줄러

**설명**: cron 반복 작업과 정한 시각 한 번 실행 작업을 새 세션에서 돌리고 결과를 열린 화면, 대화 세션, 외부 알림 채널로 알린다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `examples/schedules/checkin.yaml`, `briefing.yaml` | 정기 체크인(9, 12, 15, 18, 21시. 앞으로 3시간 일정, 답할 메일, 막힌 일만. 없으면 `[quiet]`)과 아침 브리핑(08:00). `~/.ash/schedules/` 에 복사해 쓴다. 둘 다 읽기만 하는 run |
| `/schedule <시각>에 <내용>` | 한 번 실행 작업 등록. LLM 이 알림(reminder)과 작업(task)을 가른다 |
| `/schedule YYYY.MM.DD 오전/오후 N시까지 <프롬프트>` | 반복 작업 등록 |
| `schedule` 도구 | 대화 중 "1분 뒤에 알려줘" 를 같은 규칙으로 등록. 이름은 요청에서 나온다(`slash-`, `once-` 뒤에 에이전트, 시각, 문구의 sha1 앞 8자). 같은 요청을 두 번 하면 작업은 하나다 |
| `~/.ash/schedules/*.yaml` | cron 작업 정의. `kind` 는 `reminder`(문구 그대로), `task`(에이전트 실행. 답이 정확히 `[quiet]` 거나 비면 알릴 것이 없다는 뜻이라 보내지 않고 성공으로 적는다), `tool`(도구를 `args` 로 바로 부르기), `goal`(목표 한 차례) 중 하나이고, `agent` 가 작업을 돌릴 최상위 에이전트다. `run_kind` 는 `notify`(읽고 알리기만. `task` 와 `goal` 의 기본) 또는 `act`(`bash`, `write_file`, `edit_file`, MCP 쓰기 도구까지. `tool` 의 기본). notify run 은 그 도구를 보지 못하고, 혹시 불러도 token 의 `run_kind` 로 effector 가 거부한다 |
| `POST /api/schedules/{name}` `{enabled}` | 켜기, 끄기 |
| 실행 시각 | ws `reminder`, 열린 화면이 없으면 최근 20건을 보류 큐에 두고 다음 접속 때 `missed:true` 로. `scheduler.notice_backend=postgres` 면 보류 큐가 `ash_pending_notices` 테이블에 있어 재시작해도 이어진다(알림 `id` 로 upsert). `deliver: conversation` 이면 최근 대화 세션에 `proactive_message` |

**처리 흐름**: `schedule_cmd` 또는 `tool` 에서 `classify` 로, `scheduler_loader` 저장, `SchedulerService` 루프가 때가 된 `ScheduledTask` 를 새 세션에서 실행, 알림 순. `run_until` 이 지난 작업은 `set_enabled` 로 꺼서 저장 파일에도 남기므로 재시작해도 다시 켜지지 않는다. cron 작업은 마지막으로 돌린 슬롯보다 뒤인 슬롯이 보이면 경과 시간과 무관하게 한 번 돌린다. 호스트 절전으로 정각을 여럿 지나쳐도 깨어난 뒤 가장 최근 슬롯 하나만 따라잡는다. 기동 직후에는 작업 기록(`JobBoard`, `workflow.backend=postgres` 면 재시작해도 남는다)에서 cron 작업마다 마지막으로 끝까지 돌린 실행의 슬롯을 되찾아(`_restore_last_runs`) 같은 슬롯을 다시 돌리지 않고 지나간 슬롯은 하나 따라잡는다. 기록이 없거나 돌다 죽은 실행(끝 시각이 없음)이면 60초 안의 슬롯만 돌려 켤 때마다 모든 작업이 터지지 않게 한다. 작업 실행 중 프로바이더 오류(스트림 단절 포함. `anthropic.py`, `openai.py` 가 `httpx.HTTPError` 도 `ErrorEvent` 로 바꾼다)가 나면 같은 세션에서 한 번 더 불러 모델이 한 데까지를 보고 잇는다. 또 실패하면 이유를 작업 기록의 `last_error` 에 적고 실패 알림을 보낸다.

연결이 끊긴 실패(`connection_lost`. 덮개를 닫은 Mac 이 몇 초만 깨어난 사이에 돈 차례 등)는 알리지 않고 그 차례를 1, 2, 5, 10, 20, 40, 60분 뒤에 다시 한다(`RETRY_MINUTES`). 다음 차례가 오면 지난 차례는 버리고, 재시작해도 작업 기록에서 되찾아 다시 한다. 읽기만 하는 cron `task` 작업만 다시 한다. `act`, `goal`, `tool`, 한 번 실행 작업은 바로 실패 알림이다. 같은 차례를 여러 번 다시 해도 연속 실패(`fail_streak`)는 한 번으로 센다. 프롬프트에 `[quiet]` 가 있는 작업(체크인)은 두 차례 잇달아 실패할 때 한 번만 알리고, 성공하면 처음부터 다시 센다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/scheduler/scheduler_service.py` | core | 스케줄 루프와 실행, 알림. `add_task` 는 이름 upsert(같은 이름이면 바꿔 끼움) |
| `src/ash_industry/core/scheduler/scheduler_loader.py` | core | YAML 읽기, 저장, enabled 토글, 끝난 작업 정리. 읽거나 쓴 파일의 mtime 을 작업의 등록 시각(`_since`)으로 붙인다 |
| `src/ash_industry/core/scheduler/task.py` | core | 작업 정의 |
| `src/ash_industry/core/scheduler/classify.py` | core | reminder, task 분류 |
| `src/ash_industry/core/scheduler/notice_store.py` | core | 알림 보류 큐 기본 클래스(메모리), 자연 키 |
| `src/ash_industry/core/scheduler/notice_postgres_store.py` | core | 알림 보류 큐 PostgreSQL 저장소 |
| `src/ash_industry/core/scheduler/tool.py` | core | `schedule` 도구 |
| `src/ash_industry/core/slash/schedule_cmd.py` | core | `/schedule` 핸들러와 한국어 시각 해석 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_scheduler_classify.py` |
| 단위 | `tests/unit/test_scheduler_dispatcher.py` |
| 단위 | `tests/unit/test_scheduler_notice_store.py` |
| 단위 | `tests/unit/test_scheduler_notice_postgres_store.py` |
| 단위 | `tests/unit/test_scheduler_schedule_cmd.py` |
| 단위 | `tests/unit/test_scheduler_scheduler_loader.py` |
| 단위 | `tests/unit/test_scheduler_scheduler_service.py` |
| 단위 | `tests/unit/test_scheduler_task.py` |
| 단위 | `tests/unit/test_scheduler_tool.py` |
| 통합 | `tests/integ/test_scheduler.py` |
| 통합 | `tests/integ/test_crash_recovery.py`(돌다 죽은 슬롯은 되돌리지 않고 다음 슬롯이 한 번만 돈다) |
| 단위 | `tests/unit/test_scheduler_scheduler_service.py`(notify 작업은 쓰기 도구를 못 보고, 작업 세션에 발급기와 run 종류가 간다) |

**제약과 미구현**: 돌다 죽은 실행은 다시 돌리지 않는다(알림이 두 번 가는 것보다 한 번 빠지는 쪽을 골랐다). `workflow.backend` 가 기본(`in_memory`)이면 재시작 때 기록이 없어 60초 규칙으로 돌아간다. `reminder` 보류 큐는 기본(`in_memory`)이면 재시작할 때 사라지고, postgres 백엔드에서도 상한 20건을 넘는 오래된 알림은 버린다. 화면에서는 켜고 끄기만 되고 만들기와 지우기는 `/schedule` 로 한다(`docs/api_spec.md`, `docs/view_spec.md`).

---

### scorecard: 성능 스코어카드

**설명**: 벤치마크 9개를 꼭짓점으로, 능력 축 6개를 바깥 호로, 메인 LLM 마다 다각형 하나를 그리는 레이더 그림으로 main 에이전트의 대표 성능을 보인다. 꼭짓점 실험은 기존 실험과 이식한 벤치마크를 그대로 부르는 얇은 층이고, 모든 다각형이 같은 표본, 같은 판정자(gpt-4o), 같은 기억 생성 모델(gpt-4o-mini)을 쓴다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `--polygon gpt gemma` | 그 다각형의 꼭짓점을 돌리고 `~/.ash/benchmarks/scorecard/<다각형>/<꼭짓점>.json` 에 점수, 원래 지표, Wilson 95% 구간, 모델별 토큰 사용량, 예산 비용을 남긴다. 이미 있는 꼭짓점은 캐시를 읽는다 |
| `--vertex <id>...` | 그 꼭짓점만 |
| `--quote --polygon claude` | 돌리지 않고 기준 다각형(gpt) 실측 토큰을 Claude 단가로 옮긴 꼭짓점별 견적 |
| 인자 없음 | 꼭짓점 기록을 모아 `results.json` 의 `scorecard` 키에 쓴다 |

**꼭짓점과 축**

| 축 | 꼭짓점 | 모델 역할 | 점수 |
|---|---|---|---|
| Personalization | PersonaMem-v2 | 메인 | 실서비스 조건(turns+src) 정확도 |
| Proactivity | ProactiveBench, Custom Scenario Test | 사고 | (must recall + (1 − must_not 오경보율)) / 2. decision model 없는 기본 구성. ProactiveBench 는 모델별 보정 임계치, Custom Scenario Test 는 0.85 |
| Tool Use | τ²-bench, GAIA | 메인 | pass^1, 정답 일치율 |
| Long-Horizon | KramaBench | 메인 | 공식 채점 평균. 운영 기본 max_turns, 넘침 이어가기 |
| Self-Evolving | BBEH-mini | 메인 | 실패 반성(guarded) 뒤 held-out 정확도 |
| Memory Performance | LongMemEval-s, MINT-Eval | 메인 | 실서비스 조건(turns+src) 정확도 |

**예산**: Anthropic 호출만 상한(`scorecard_config.json` 의 `budget.cap_usd`)이 있다. 예산 provider 의 다각형은 꼭짓점마다 기준 다각형의 실측 토큰으로 견적을 내(캐시 할인 없이, 여유 배율을 곱해) 누적 비용과 더해 상한을 넘으면 그 꼭짓점을 건너뛴다. 꼭짓점 도중 실제 비용이 상한에 닿으면 `BudgetExhausted` 로 멈추고 그 꼭짓점은 기록하지 않는다(실험의 `except Exception` 에 삼켜져 오답으로 캐시되지 않게 `BaseException` 을 잇는다).

**넘침 문구와 캐시**: GAIA 와 KramaBench 의 문항 캐시는 넘친 풀이에 넘침 문구의 해시(`OVERFLOW_PROMPT`)를 남긴다. 문구가 바뀌면 넘친 풀이만 다시 풀고, 넘치지 않은 풀이는 그 문구를 본 적이 없어 캐시를 그대로 쓴다.

**판정자 편향 확인**: `uv run python -m scripts.experiments.scorecard_judge_bias` 는 판정 LLM 을 쓰는 꼭짓점(LongMemEval-s, MINT-Eval)의 답을 다른 계열 판정자(claude-sonnet-5-5)로 다시 채점해, 다각형마다 두 판정의 정답률, 일치율, Cohen's kappa, 뒤집힌 수를 `results.json` 의 `scorecard_judge_bias` 키에 쓴다. 객관식과 기권은 코드가 채점해 다시 부르지 않고, 새 판정은 `~/.ash/benchmarks/cache/judge_bias.jsonl` 에 캐시해 다시 돌리면 읽기만 한다. 스코어카드와 같은 Anthropic 상한을 쓴다. τ²-bench 의 사용자 시뮬레이터(gpt-4o)는 다시 돌려야 해서 이 확인에 넣지 않았다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `scripts/experiments/ash_scorecard.py` | scripts | 꼭짓점 실행, 캐시, 예산 판정, results.json 쓰기 |
| `scripts/experiments/scorecard_points.py` | scripts | 점수 변환, Wilson 구간, 비용과 견적, 예산 판정, 두 판정의 비교와 kappa(순수 함수) |
| `scripts/experiments/scorecard_judge_bias.py` | scripts | 기억 꼭짓점 답을 다른 계열 판정자로 다시 채점 |
| `scripts/experiments/scorecard_meter.py` | scripts | provider 스트림 끝에서 모델별 토큰 사용량 계량 |
| `scripts/experiments/scorecard_config.json` | scripts | 다각형(메인, 사고 모델, 색), 꼭짓점, 축 색, 판정자, 단가, 예산 |
| `scripts/experiments/models.py` | scripts | 모델 이름으로 provider 와 키 선택(Claude 는 `ANTHROPIC_API_KEY`) |
| `scripts/docs_experiment_figures.py` | scripts | `exp_scorecard` 레이더 그림 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_scorecard_points.py` |
| 단위 | `tests/unit/test_scorecard_proactivebench.py` |
| 단위 | `tests/unit/test_scorecard_tau2.py` |
| 단위 | `tests/unit/test_scorecard_gaia.py` |
| 통합 | `tests/integ/test_scorecard.py` |

**제약과 미구현**: 단가는 설정 파일의 가정값이다. 견적은 기준 다각형과 모델별 호출 수가 같다고 보므로, 차례를 더 쓰는 모델은 견적보다 많이 쓸 수 있다. decision model 별 Proactivity 비교는 아직 없다.

---

### session: 세션 관리

**설명**: 세션 메타와 메시지를 jsonl 또는 PostgreSQL 에 영속하고, 목록, 새로 만들기, 분기, 삭제, 이력 조회, 대화 내보내기, 토큰 비용 보고, 옛 데이터 정리를 제공한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `GET /api/sessions`, `/sessions` | 세션 목록 |
| `POST /api/sessions {agent}` | 새 세션 |
| `POST /api/sessions/{session_id}/branch`, `/branch [session_id]` | 분기 세션(에이전트 유지). `/branch` 인자가 없으면 명령을 친 세션 |
| `DELETE /api/sessions/{session_id}` | 삭제(그 세션의 장기 기억과 작업 기억도). 연결이 붙은 세션은 거절. 연결 확인과 삭제는 세션 잠금 안에서 한다 |
| `GET /api/sessions/{session_id}/messages` | 텍스트 이력 |
| `/export md\|json` | 명령을 친 세션의 대화 파일 내보내기 |
| `/cost` | 명령을 친 세션의 모델별 토큰 사용량과 추정 비용 |
| `/cleanup agents\|stm\|tests [confirm]` | 옛 데이터 현황, `confirm` 이 있을 때만 삭제(per_agent 세션은 보존) |

**처리 흐름**: `session_router` 또는 슬래시 핸들러에서 `SessionRegistry` 와 세션 저장소(`JsonlSessionRepo`, `PostgresSessionRepo`)로, 메타와 메시지 append 순.

**저장 형식**: 항목(`SessionEntry`)마다 `turn_id` 가 있다. 루프가 만든 메시지는 그 턴의 id 를 갖고, 사용자 말, 선응답, 🔔 처럼 그 자리에 고정인 항목은 없다(jsonl 은 줄의 필드, Postgres 는 `ash_entries.turn_id` 열로 `IF NOT EXISTS` 추가. 옛 항목은 없음으로 읽힌다). `get_messages` 는 `order_by_turn` 으로 같은 턴의 항목을 그 턴의 마지막 항목 자리에 한 묶음으로 모은다. 보통 턴은 이미 연속이라 그대로이고, 뒤로 넘긴 턴은 결과가 다음 턴 뒤에 저장돼도 통째로 다음 턴 뒤에 온다(모델은 tool_use 바로 뒤의 tool_result 를 요구한다). `skip_turns` 로 아직 도는 턴을 뺄 수 있다. 분기는 `turn_id` 를 함께 복사한다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/session/session_protocol.py` | agent_layer | 저장소 기본 클래스, 세션 엔트리, 메타 모델, 턴 되모으기(`order_by_turn`, 순수 함수) |
| `src/ash_industry/agent_layer/session/jsonl.py` | agent_layer | 세션별 JSONL 저장소 |
| `src/ash_industry/agent_layer/session/postgres.py` | agent_layer | PostgreSQL 세션 저장소. `append` 는 항목 삽입과 `message_count` 갱신을 한 트랜잭션에 |
| `src/ash_industry/ui/web/router/session_router.py` | ui | 세션 REST |
| `src/ash_industry/core/slash/export_cmd.py` | core | `/export` 핸들러 |
| `src/ash_industry/core/slash/cost_cmd.py` | core | `/cost` 핸들러 |
| `src/ash_industry/core/slash/cleanup_cmd.py` | core | `/cleanup` 핸들러 |
| `src/ash_industry/ui/web/static/app/session.js` | ui | 세션 목록, 전환, 분기, 생성, 재연결 |
| `src/ash_industry/ui/web/static/app/usage.js` | ui | SYSTEM 카드(SET 화면) 토큰, 비용 집계 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_session_cleanup_cmd.py` |
| 단위 | `tests/unit/test_session_cost_cmd.py` |
| 단위 | `tests/unit/test_session_export_cmd.py` |
| 단위 | `tests/unit/test_session_ash_config.py` |
| 단위 | `tests/unit/test_session_jsonl.py` |
| 단위 | `tests/unit/test_session_session_protocol.py` |
| 단위 | `tests/unit/test_session_session_registry.py` |
| 단위 | `tests/unit/test_session_postgres.py`(가짜 asyncpg 위에서 append 가 항목과 수를 한 트랜잭션에) |
| 통합 | `tests/integ/test_session.py` |

**제약과 미구현**: Web HUD 세션 목록은 프로세스가 띄운 것만 보인다. Postgres 저장소에서 분기는 히스토리가 복사되지 않은 빈 새 세션이다(`docs/view_spec.md`).

---

### settings: 설정 화면

**설명**: 화면에서 고칠 수 있는 설정(voice, proactive, thought, focus 의 일부, HUD 단축키 `shortcuts`, LIVE 카드 `live`)을 `~/.ash/settings.yaml` 에 저장하고 같은 요청 안에서 지금 프로세스에 쓴다. 이 파일은 설정 원천 중 가장 앞(yaml, 환경변수, `.env` 순)이라 compose 가 넣은 환경변수도 이기고, 다음 기동도 같은 값으로 뜬다. 바로 쓸 수 없는 키(`thought.enabled`)만 재시작 대기로 남고, 재시작은 SET 화면의 버튼이 Ion 또는 백엔드 자기 재시작으로 한다. 전체 적용값은 이름이 비밀값처럼 보이는 항목(`*_key`, `*_token`, `*_dsn`, `*webhook*` 등)을 `***` 로 가려 보인다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `GET /api/settings` | `fields`(고칠 수 있는 항목의 형식과 범위), `editable`(그 항목의 적용값), `pending`(저장했지만 아직 반영되지 않은 값), `effective`(가린 전체 적용값), `path` |
| `PUT /api/settings {voice?, proactive?, thought?, focus?, shortcuts?, live?, security?}` | 허용 목록 밖 필드, 범위나 형식 밖 값, 다른 단축키와 겹치는 단축키는 422(`detail[].msg` 에 이유). 바뀐 게 있으면 yaml 을 원자적으로 쓰고 `changed: true`. 프로세스에 쓴 키는 `applied`, 못 쓴 키는 `restart_required: true` 와 `restart_keys` |
| `GET /api/settings/preferences`, `PUT /api/settings/preferences {text}` | 먼저 말하기 선호 파일의 전체 글(4000자). 같은 글이면 `changed: false`. 성찰이 매번 읽으므로 다음 성찰부터 반영 |
| `POST /api/restart` | 열린 HUD 전부에 `restarting` 을 보내고 프로세스가 정상 종료(exit 0)해 Docker 의 `restart: unless-stopped` 가 다시 띄운다. 컨테이너 밖이면 409 |
| `GET /api/health` | `{ok: true}`. 데스크톱 셸과 Ion 이 백엔드 확인에 쓴다 |
| HUD `SET` 화면 | 폼을 `fields` 로 그리고 바뀐 값만 보낸다. 반영된 키와 재시작 대기 키를 상태 줄에, 대기 항목은 행에 표시. 422 면 서버가 준 이유를 칸 이름과 함께 보인다. RESTART BACKEND 는 `/ion/restart` 가 안 되면 `/api/restart` |
| HUD 단축키(`shortcuts.voice_start`, `voice_stop`, `agent_prev`, `agent_next`) | HUD 창에 포커스가 있을 때만 듣는다. 기본 `Ctrl+Shift+Enter`(듣기 토글, 데스크톱 전역 단축키와 같은 동작), `Escape`(읽기 멈춤), `Ctrl+Shift+ArrowLeft`/`ArrowRight`(에이전트 전환, 화살표 클릭과 같다). 형식은 `Ctrl`, `Alt`, `Shift`, `Meta` 를 `+` 로 잇고 끝에 `KeyboardEvent.key` 이름(글자, 숫자, F1~F12, Enter, Escape, Space, 방향키 등). macOS 의 `Ctrl` 은 Control 키다 |

**처리 흐름**: `settings_router` 에서 `SettingsPatch` 검증, `validate_effective` 가 patch 를 지금 적용값(env 포함)에 얹어 섹션 모델 규칙(단축키 넷이 서로 다른지)을 보고, `SettingsOverlay.apply` 가 저장된 yaml 위에 patch 를 얹고(`merge_patch`), 합친 결과가 `AshSettings` 로 읽히는지 본 뒤 임시 파일을 바꿔 끼우고, `SettingsApplier.apply` 가 지금 적용값과 다른 키만(`changed_values`) 아래 표대로 쓰는 순. 기동 때는 `AshSettings.settings_customise_sources` 가 yaml 을 읽는다. 재시작은 `ProcessRestart` 가 응답이 나간 뒤 자기에게 SIGTERM 을 보내 uvicorn 의 종료 훅(세션 저장)을 돌리고, 10초를 넘기면 바로 끝낸다(`docker restart` 의 t 와 같다).

**키별 반영 방식**: 설정 객체(`AshSettings` 의 하위 모델)는 프로세스에 하나라 값을 쓰면 읽는 쪽이 바로 본다. 만들 때 값을 복사한 객체는 다시 만들거나 제공자(provider)로 매번 읽게 했다.

| 키 | 값을 보는 객체 | 방식 |
|---|---|---|
| `voice.stt_provider`, `stt_fallback`, `tts_provider`, `whisper_model_size` | `WebState.voice_service`(`VoiceService.from_config`), `translate_english` | `WebState.rebuild_voice` 로 재생성(모델 적재가 있어 스레드에서). 열린 연결은 접속 인사가 모드를 정하므로 화면이 다시 붙는다 |
| `voice.stt_lang`, `voice.tts_lang` | `ws_router` 가 접속과 TTS 요청마다 `settings.voice` 에서 읽음 | 공유 객체. `stt_lang` 은 화면이 다시 붙어야 쓴다 |
| `voice.wake_threshold` | `WebState.wake` 팩토리가 감지기를 만들 때 읽음 | 공유 객체. 화면이 다시 붙을 때 새 감지기 |
| `voice.command_max_sec`, `voice.command_max_chars` | `ws_router` 가 녹음을 받을 때마다 `settings.voice` 에서 읽어 `run_stt` 에 넘김 | 공유 객체. 다음 녹음부터 |
| `voice.overhear_speak` | `WebState` 가 말하기 직전마다 `settings.voice` 에서 읽음 | 공유 객체. 바로 반영하고 `overhear_changed` 로 카드를 다시 그린다 |
| `voice.overhear_enabled` | `ws_router` 가 소리 프레임마다 `settings.voice` 에서 읽음 | 공유 객체. 바로 반영하고 `overhear_changed` 를 열린 HUD 전부에 보낸다 |
| `proactive.enabled` | 세션 조립(`AgentProfile.proactivity_factory`) | 공유 객체 + 열린 세션은 `AgentSession.set_proactivity` 로 코어를 다시 묶음 |
| `proactive.daemon_enabled`, `daemon_trigger`, `daemon_interval_sec`, `daemon_idle_sec` | `IntervalTrigger`, `IdleTrigger`(복사), `ProactivityDaemon` | `WebLifecycle.restart_daemon` 이 트리거를 다시 만들고 daemon 을 다시 띄움(끄면 내림) |
| `proactive.confidence_threshold` | `FeedbackLearner`(출발 임계치 복사) | 에이전트마다 `FeedbackLearner.reset` 으로 새 출발점. 학습한 값은 버린다 |
| `proactive.cooldown_sec` | `DefaultProactivityPolicy`(세션마다, 복사) | `cooldown_provider` 로 매번 설정에서 읽음 |
| `proactive.quiet_hours`, `daily_cap` | `DefaultProactivityPolicy`(조립 때 복사), `DailyCap`(에이전트마다) | 열린 세션은 `set_proactivity` 로 코어를 다시 묶음 |
| `security.no_always_tools`, `hard_blocked_tools` | sandbox(세션마다, 스케줄러, 기동 때 복사) | 재시작 대기(`restart_required`) |
| `thought.router_threshold` | `ThoughtRouter`(세션마다, 복사) | `threshold_provider` 로 매번 설정에서 읽음 |
| `thought.enabled` | open loop 저장소, 사고 엔진, 답 분류기, `/journal` 명령 등 기동 때 구조 | 재시작 대기(`restart_required`) |
| `focus.enabled` | `WebState.focus` | `WebState.rebuild_focus` 로 만들거나 내려놓음 |
| `live.auto_close` | 백엔드는 쓰지 않는다. HUD 의 `live-view.js` 가 작업이 끝날 때마다 `GET /api/settings` 의 `editable.live` 를 읽는다 | 공유 객체에 쓰기만. 모든 창에서 다음에 끝나는 작업부터. 읽지 못하면 닫지 않는다 |
| `shortcuts.*` | 백엔드는 쓰지 않는다. HUD 의 `shortcuts.js` 가 시작할 때 `GET /api/settings` 의 `editable.shortcuts` 를, SET 에서 저장하면 응답의 같은 값을 읽는다 | 공유 객체에 쓰기만. 다른 창은 새로 고치거나 SET 을 열면 반영. 읽지 못하면(접근 키 없음, 백엔드 없음) 화면 기본값 |

정의 파일이 `proactive` 를 고정한 팀 에이전트는 설정 사본을 들므로 그 사본에도 같은 값을 쓴다(`enabled` 는 정의대로 둔다).

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/settings_overlay.py` | app | 허용 목록(`SettingsPatch`), 필드 정의 유도, 비밀값 가림, yaml 읽기와 쓰기 |
| `src/ash_industry/ash_config.py` | config | yaml 원천(`ASH_SETTINGS_FILE`, 기본 `~/.ash/settings.yaml`), `ShortcutsConfig`(형식 `SHORTCUT_PATTERN`, 겹침 검사 `canonical_shortcut`) |
| `src/ash_industry/ui/web/settings_applier.py` | ui | 저장값을 프로세스 객체에 쓰기(`changed_values`, `SettingsApplier`), 재시작 대기 키 |
| `src/ash_industry/ui/web/process_restart.py` | ui | 자기 재시작(`ProcessRestart`): Docker 아래에서만, 응답 뒤 SIGTERM, 10초 상한 |
| `src/ash_industry/ui/web/web_lifecycle.py` | ui | `restart_daemon`: 트리거 재생성과 daemon 재기동 |
| `src/ash_industry/ui/web/web_state.py` | ui | `rebuild_voice`, `rebuild_focus` |
| `src/ash_industry/core/proactive/policy.py`, `feedback.py`, `src/ash_industry/agent_layer/thought/router.py` | core, agent | `cooldown_provider`, `reset`, `threshold_provider` |
| `src/ash_industry/core/session.py` | core | `set_proactivity` |
| `src/ash_industry/app/agent_profile.py`, `session_builder.py`, `app_context.py`, `infra_builder.py` | app | 제공자 주입(`cooldown_provider`, `threshold_provider`), `ctx.external_trigger` 보관(트리거 재생성용) |
| `src/ash_industry/ui/web/router/settings_router.py` | ui | `GET /api/settings`, `PUT /api/settings`, `GET/PUT /api/settings/preferences`(원자적 쓰기), `POST /api/restart`, `GET /api/health` |
| `src/ash_industry/ui/web/static/app/settings.js` | ui | 설정 폼(단축키 묶음과 안내 포함), 반영과 재시작 대기 표시, 422 이유 표시, 데스크톱 카드, 재시작 버튼(Ion 먼저, 백엔드 자기 재시작으로 폴백) |
| `src/ash_industry/ui/web/static/app/shortcut-combo.js` | ui | 단축키 문자열 읽기와 키 이벤트 맞추기(수정키 집합이 정확히 같을 때만), 기본값 |
| `src/ash_industry/ui/web/static/app/shortcuts.js` | ui | 단축키 설정 읽기와 keydown 하나로 동작 보내기(반복 키, 한글 조합 중, 확인 창, 승인 창은 무시. 승인 창에서도 읽기 멈춤은 받는다) |
| `src/ash_industry/ui/web/static/app/events.js`, `shell.js` | ui | `restarting` 이벤트로 `연결 끊김 — 재시작 중` 표시 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_settings_settings_overlay.py` |
| 단위 | `tests/unit/test_settings_ash_config.py` |
| 단위 | `tests/unit/test_settings_settings_applier.py` |
| 단위 | `tests/unit/test_settings_process_restart.py` |
| 단위 | `tests/unit/test_proactive_policy.py`(cooldown provider, learner reset), `tests/unit/test_thought_router.py`(threshold provider) |
| 통합 | `tests/integ/test_settings.py` |

**제약과 미구현**: `thought.enabled` 는 재시작해야 반영된다. 허용 목록 밖(LLM, 메모리 백엔드, 비밀값)은 `.env` 로만 고친다. 음성 키는 서버는 바로 바뀌지만 화면은 접속 인사가 모드를 정하므로 저장 뒤 다시 붙는다(대화 화면이 새로 그려진다). `focus.enabled` 를 끄면 새 `/focus` 는 막히지만 진행 중이던 작업은 끝까지 돈다. 자기 재시작은 `/.dockerenv` 로 컨테이너 안인지 보고 받으므로 restart 정책 없이 띄운 컨테이너에서는 종료가 곧 끝이다(compose 는 `unless-stopped`). 자기 재시작은 Docker 의 RestartCount 를 올리므로 10분 안에 3번 누르면 Ion 이 `restart_loop` 사고를 연다(Ion 의 `docker restart` 는 올리지 않아 그쪽이 먼저다). Ion 은 15초마다 health 를 보고 3회 연속 실패(약 30~45초)면 `backend_down` 사고를 여는데, 종료 훅과 기동이 그 안에 끝나야 하고 넘기면 사고가 열린다.

---

### skills: 스킬(명령 매크로)

**설명**: Markdown/YAML 스킬 파일을 읽어 이름과 별칭으로 찾고, `/스킬 인자` 입력을 프롬프트로 펼친다. 승인된 절차도 스킬로 등록된다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `~/.ash/skills/*.md`, `*.yaml` | 스킬 등록 |
| `/<스킬 이름> <인자>` | 스킬 본문으로 펼친 프롬프트가 에이전트에 들어간다 |

**처리 흐름**: `AgentSession._prompt` 에서 `SkillRegistry.expand` 로, 이름과 별칭 조회, 인자 치환 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/skills/skills_registry.py` | core | 스킬 로드, 조회, 입력 확장 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_skills_skills_registry.py` |
| 통합 | `tests/integ/test_skills.py` |

**제약과 미구현**: 없음.

---

### send_now: 일하는 동안 말 보내기

**설명**: 에이전트가 일하는 동안 사용자가 보낸 말을 턴을 끊지 않고 대기열에 담는다. 그 턴이 도구 결과를 받으면 다음 모델 호출 전에 같은 턴의 사용자 메시지로 붙이고, 턴이 끝났는데 남았으면 보낸 순서대로 다음 턴으로 보낸다. 지금 보내기는 도구가 도는 턴을 뒤로 넘기고(`turn_detach`) 글만 쓰는 턴은 멈춰, 대기 중인 말에 바로 답하게 한다. 아직 건네지 않은 말은 되가져올 수 있다. Claude Code 의 대기 메시지와 `chat:sendNow`(Ctrl+Enter) 동작을 따랐다(`code.claude.com/docs/en/interactive-mode`).

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 일하는 중 ws `user_message{text, id, attachments?}` | 대기열에 담고 `queue_changed`. 같은 `id` 는 한 번. 첨부 그림은 대기 항목에 함께 실려 건넬 때 모델 호출에만 붙고(기록에는 안내 줄만), 뒤에서 도는 작업으로 간 지시도 같다 |
| 그 턴의 도구 결과 뒤 | 대기 말을 빈 줄로 이어 사용자 메시지 하나로 붙이고 `queue_delivered`. 기록에도 그 자리에 남는다 |
| 턴이 끝났는데 대기 말이 남음 | `queue_delivered` 뒤 그 말로 다음 턴(떼어 낼 수 있는 턴) |
| ws `send_now`, 도구 실행 중 | 턴을 선응답 `하던 작업은 뒤에서 이어 할게요. 끝나면 알려 드릴게요.` 로 떼어 내고 대기 말이 다음 턴 |
| ws `send_now`, 글만 쓰는 중 | 그 단계를 멈추고(한 데까지는 기록) 대기 말이 다음 턴 |
| ws `abort` | 위와 같이 멈추고 대기 말이 다음 턴 |
| ws `queue_take` | 대기 말을 되가져와 그 연결에 `queue_taken`, 대기열은 빈다 |
| 대화는 한가하고 그 세션에 뒤에서 도는 작업이 있을 때 ws `user_message` | 작은 모델(`SteerRouter`)이 "도는 작업에 대한 지시인가, 새 요청인가" 를 한 번 가른다. 지시면 그 작업의 대기열에 넣고 대화에는 사용자 말과 선응답(`proactive_message{kind:"filler"}`, 예: `진행 중인 영상에 반영할게요.`)이 바로 붙으며 그 작업의 별에 `지시 N건 대기`. 그 작업의 다음 도구 결과 뒤에 같은 턴으로 붙고, 그때 별은 `지시 N건 반영` 으로 바뀌어 작업이 끝날 때까지 남는다. 새 요청이면 새 턴. 작은 모델이 실패하면 작업이 하나일 때만 그 작업으로 |
| ws `background_stop{task_id, session_id}`(별 메시지의 멈추기) | 그 작업만 멈춘다. 도는 도구 호출이 끝난 뒤 다음 확인 자리에서 멈추고, 한 데까지는 기록에 남으며 답은 `작업을 멈췄어요.`. 그 작업이 읽지 못한 지시는 대화의 다음 턴이 된다 |
| 에이전트 사이 위임, 스케줄, Focus | 대기열을 쓰지 않는다(지금처럼 3초 기다린 뒤 거절) |

**처리 흐름**: `ws_router` 가 `AgentSession.enqueue` 로 바쁠 때만 `TurnInbox` 에 담고, `AgentHarness.run` 이 그 턴의 꺼내기 함수(뒤로 넘긴 턴이면 꺼내지 않음)를 `run_agent_loop` 에 넘겨 `_deliver_queued` 가 도구 결과 뒤에 붙인다. `prompt` 가 끝나면 `_flush_queue` 가 남은 말로 다음 턴을 띄운다. `send_now` 는 `TurnChannel.tools_running` 을 보고 `request_detach`(`TurnDetach` 가 시계를 기다리지 않고 떼어 냄) 또는 `abort` 를 고른다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/turn_inbox.py` | agent_layer | 세션별, 작업별 대기열. 순서, 같은 id 한 번, 꺼내면 비움 |
| `src/ash_industry/agent_layer/thought/steer_router.py` | agent_layer | 뒤에서 작업이 돌 때 온 말을 작업 지시와 새 요청으로 가르는 작은 모델, 실패 규칙 |
| `src/ash_industry/agent_layer/loop.py` | agent_layer | 도구 결과 뒤 대기 말 붙이기(`_deliver_queued`) |
| `src/ash_industry/agent_layer/harness.py` | agent_layer | 턴마다 꺼내기 함수. 뒤로 넘긴 턴은 꺼내지 않는다 |
| `src/ash_industry/agent_layer/turn_channel.py` | agent_layer | 도는 도구 수, 지금 떼어 내기 요청 |
| `src/ash_industry/core/turn/turn_detach.py` | core | 지금 떼어 내기 요청이 오면 시계를 기다리지 않는다 |
| `src/ash_industry/core/session.py` | core | `enqueue`, `take_back`, `send_now`, 턴이 끝나면 다음 턴으로(`_flush_queue`) |
| `src/ash_industry/ui/web/router/ws_router.py` | ui | `user_message` 의 대기, `send_now`, `queue_take`, `connected.queued` |
| `src/ash_industry/ui/web/static/app/queue.js` | ui | 대기 목록, 건네진 말을 대화에 붙이기, 되가져오기 |
| `src/ash_industry/ui/web/static/app/composer.js` | ui | 일하는 중 입력을 막지 않음, Ctrl(Cmd)+Enter, ↑, Esc |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_send_now_turn_inbox.py` |
| 단위 | `tests/unit/test_send_now_loop.py` |
| 단위 | `tests/unit/test_send_now_steer_router.py` |
| 단위 | `tests/unit/test_turn_turn_detach.py`(지금 떼어 내기), `tests/unit/test_turn_turn_channel.py`(도는 도구 수) |
| 통합 | `tests/integ/test_send_now.py`(도구 중 대기는 같은 턴, 남은 말은 다음 턴, 지금 보내기의 떼어 내기와 멈춤, 되가져오기, 뒤로 넘긴 작업에 지시 보내기, 새 요청은 새 턴, 작업 멈추기와 읽지 못한 지시의 다음 턴) |

**제약과 미구현**: 대기 말은 프로세스 메모리라 재시작하면 사라진다. 글만 쓰는 중(도구 없이 답만 쓰는 턴)에 보낸 말은 그 턴이 끝난 뒤 다음 턴이 된다. 화면 하나가 되가져오면 다른 화면의 대기 목록도 빈다. 뒤에서 도는 작업으로 간 지시는 그 작업이 다음 도구 결과를 받을 때까지 읽히지 않는다(되가져오기는 대화 대기열만). 작업 멈추기는 도는 도구 호출(미디어 워커의 렌더 잡 등)을 끊지 않고 그 호출이 끝난 뒤 멈춘다. 작은 모델의 판정이 틀리면 지시가 엉뚱한 작업이나 새 턴으로 갈 수 있다(별의 멈추기로 바로잡는다).

### task_pattern: 작업 패턴 기억

**설명**: 사용자가 알려 준 일하는 방식(언제, 어떻게)을 부른 에이전트 전용 절차 기억으로 저장하고, 같은 종류 요청에서 그 에이전트에게만 떠올려 되묻지 않게 한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `remember_task_pattern` 도구 | 부른 에이전트 범위로 패턴 저장 |
| `/patterns` | 지금 에이전트의 작업 패턴 목록 |
| `/patterns forget <이름>` | 삭제 |
| 실패 반성의 작업 패턴 초안(`procedures`) | `/procedures approve pattern-<이름>` 으로 승인하면 그 에이전트의 작업 패턴으로 저장 |

**처리 흐름**: `task_pattern` 도구에서 `memory.long_term.task_pattern` 변환으로, `MemoryService.remember` 저장, 회상 때 질의 맞추기 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/memory/long_term/task_pattern.py` | memory | 작업 방식을 절차 기억으로 바꾸고 질의에 맞추기 |
| `src/ash_industry/core/tools/task_pattern.py` | core | `remember_task_pattern` 도구 |
| `src/ash_industry/core/slash/patterns_cmd.py` | core | `/patterns` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_task_pattern_patterns_cmd.py` |
| 단위 | `tests/unit/test_task_pattern_task_pattern.py` |
| 통합 | `tests/integ/test_procedures.py`(반성 초안을 승인한 패턴이 다음 요청에 들어감) |

**제약과 미구현**: 반성이 낸 작업 패턴은 승인 전까지 `~/.ash/procedures/` 의 초안 파일이고 기억에 들어가지 않는다.

---

### thought: inner thought

**설명**: 요청 시점과 성찰 시점에 별도 LLM 호출로 해석, 결정, 확신도를 담은 `ThoughtFrame` 을 만들어 메인 턴 프롬프트에 끼우고 로그로 남긴다. router decision model 이 켜져 있으면 요청마다 사고를 돌릴지 정한다. 키워드로 판정이 안 되는 짧은 답(🔔 피드백, 음성 승인)을 분류한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 요청 턴 | ws `thought_route{think, p_think}`(router 가 켜졌을 때), `inner_thought`, `thought_end`. think 면 사고 결과가 다음 턴 시스템 프롬프트에 한 번 들어간다 |
| 성찰 | `DecisionGatedEngine` 이 decision model 을 먼저 묻고(전체 판단, 항목별 판단), 문턱 아래면 사고 LLM 을 부르지 않는다. 넘으면 가장 높은 항목을 앵커로 사고를 돌리고, 말에 앵커 낱말이 없으면 침묵한다(`anchor missing`) |
| ws `reply_classify{kind, id, text, context, has_always}` | `reply_classified{verdict}`. 모델이 없거나 6초 안에 답하지 못하면 `other`, `unclear` |
| 🔔 답이 아닌 보통 말(명령 제외) | 세션이 뒤에서 `correction` 분류(직전 답, 다음 말)를 한 번 돌려 `correction` 이면 그 답의 턴 일화를 `outcome=failure` 로 바꾸고 교정 글을 `correction` 에 남긴다. 반성(`procedures`)이 "사용자가 바로잡은 말" 로 읽는다. 응답을 막지 않는다 |

**처리 흐름**: `AgentSession._route` 에서 `router` (`model_layer.decision`) 로, `engine` 이 `prompt` 템플릿과 회상 콜백으로 `ThoughtFrame` 생성, `composer` 조립, `log` 싱크 저장 순. 분류는 `ws_tasks` 에서 `reply.ReplyClassifier` 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/thought/engine.py` | agent_layer | 기본 inner thought 엔진 |
| `src/ash_industry/agent_layer/thought/thought_protocol.py` | agent_layer | 엔진 기본 클래스와 회상 콜백 타입 |
| `src/ash_industry/agent_layer/thought/thought_types.py` | agent_layer | `ThoughtRequest`, `ThoughtFrame`, 행동 후보 |
| `src/ash_industry/agent_layer/thought/prompt.py` | agent_layer | 프롬프트 템플릿 로드와 채우기 |
| `src/ash_industry/agent_layer/thought/composer.py` | agent_layer | 프레임을 메인 프롬프트 텍스트로 |
| `src/ash_industry/agent_layer/thought/log.py` | agent_layer | 프레임을 LTM, 작업 기억 메모 싱크로 |
| `src/ash_industry/agent_layer/thought/router.py` | agent_layer | think, direct 판정 |
| `src/ash_industry/agent_layer/thought/decision_gate.py` | agent_layer | 성찰에서 decision model 을 사고보다 먼저 묻고, 항목별 판단과 앵커를 정한다 |
| `src/ash_industry/agent_layer/thought/anchor_check.py` | agent_layer | 말이 앵커의 숫자, 이름, 핵심 낱말을 담았는지(순수 함수) |
| `src/ash_industry/agent_layer/thought/reply.py` | agent_layer | 짧은 답 분류기 |
| `src/ash_industry/model_layer/decision.py` | model_layer | decision model(System One API) 클라이언트 |
| `src/ash_industry/ui/web/static/app/reply.js` | ui | 화면에서 `reply_classify` 요청 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_thought_anchor_check.py` |
| 단위 | `tests/unit/test_thought_composer.py` |
| 단위 | `tests/unit/test_thought_decision.py` |
| 단위 | `tests/unit/test_thought_decision_gate.py` |
| 단위 | `tests/unit/test_thought_engine.py` |
| 단위 | `tests/unit/test_thought_log.py` |
| 단위 | `tests/unit/test_thought_prompt.py` |
| 단위 | `tests/unit/test_thought_reply.py` |
| 단위 | `tests/unit/test_thought_router.py` |
| 단위 | `tests/unit/test_thought_session_builder.py` |
| 단위 | `tests/unit/test_thought_thought_protocol.py` |
| 단위 | `tests/unit/test_thought_thought_types.py` |
| 통합 | `tests/integ/test_thought.py` |

**제약과 미구현**: 클라우드 provider 에서 race(병렬) 타이밍이 맞는지 미측정이다(`TODO.md`). router 가 direct 로 판정한 턴에는 사고와 💬 filler 가 없다(`docs/view_spec.md`).

---

### tools: 내장 도구와 사용자 도구

**설명**: 파일 읽기, 쓰기, 고치기, 목록, glob, grep, 셸, 웹 가져오기, 웹 검색 내장 도구와, 디렉터리의 `.py` / `.yaml` 사용자 도구를 레지스트리에 등록한다. 화면은 세션 에이전트의 도구와 승인 필요 여부를 보인다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 에이전트의 tool_call | `bash`, `read_file`, `write_file`, `edit_file`, `list_dir`, `glob`, `grep`, `web_fetch`, `web_search` 실행 결과 |
| `~/.ash/tools/*.py`, `*.yaml` | 기동 때 사용자 도구 등록. 같은 이름의 내장 도구를 덮어쓴다 |
| `GET /api/tools?session_id=`, `/tools` | 도구 목록(`approval` 표시) |
| `uv run python -m scripts.experiments.gaia_bench --model M [--limit N] [--seed S] [--concurrency C]` | GAIA validation 점수(스코어카드 Tool Use 꼭짓점). 첨부 없는 Level 1, 2 문항을 `web_search`, `web_fetch` 만 준 운영 루프(`max_turns` 20, 넘침 이어가기)로 풀고 공식 scorer 로 채점한다. `run_vertex()` 가 `{score, n, raw, detail, errors}` 를 돌려주고 CLI 는 점수만 출력한다(문항과 정답은 찍지 않는다). 같은 (모델, 문항, 설정)은 `~/.ash/benchmarks/gaia/cache/` 를 읽어 다시 부르지 않는다 |

**처리 흐름**: `InfraBuilder` 에서 내장 도구(셸과 파일 도구 일곱은 `ASH_EFFECTOR__URL` 이 있으면 원격 도구, 없으면 capability 에 묶인 로컬 도구. effector 기능)와 `tools_loader` 로 `ToolRegistry` 등록, 세션 에이전트 경계로 거르기, 도구 실행기 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/tools/builtin/bash.py` | core | `bash`. 셸에는 허용 목록(`PATH`, `HOME`, `USER`, `SHELL`, `TERM`, `TZ`, `LANG`, `LC_ALL`, `TMPDIR`)의 환경변수만 넘긴다. 새 세션으로 띄워 시간 초과(상한 600초)와 취소 때 자식까지 그룹째 죽인다. compose 에서는 `ash-effector` 안에서 돈다(effector 기능) |
| `src/ash_industry/core/tools/builtin/read_file.py` | core | `read_file` |
| `src/ash_industry/core/tools/builtin/write_file.py` | core | `write_file` |
| `src/ash_industry/core/tools/builtin/edit_file.py` | core | `edit_file` |
| `src/ash_industry/core/tools/builtin/list_dir.py` | core | `list_dir` |
| `src/ash_industry/core/tools/builtin/glob.py` | core | `glob` |
| `src/ash_industry/core/tools/builtin/grep.py` | core | `grep` |
| `src/ash_industry/core/tools/builtin/web_fetch.py` | core | `web_fetch`(공개 주소만, 리다이렉트마다 사설, loopback, 링크 로컬 주소 차단, 10MB 상한, HTML 은 글로, PDF 는 앞 50쪽 글을 `[page N]` 과 함께, 첫 줄에 최종 URL) |
| `src/ash_industry/core/tools/builtin/web_search.py` | core | `web_search`(Brave, 키 없으면 DuckDuckGo). `freshness`(day, week, month, year)로 기간을 걸고, 결과마다 `Source: <도메인>, <게시일>` |
| `src/ash_industry/core/tools/tools_loader.py` | core | 파일 기반 도구 로딩 |
| `src/ash_industry/ui/web/static/app/tools.js` | ui | SYSTEM 카드(SET 화면) 도구 목록 |
| `scripts/experiments/gaia_bench.py` | scripts | GAIA 표본(레벨 비례 층화 40, seed), 웹 도구 실행기(사설 주소와 GAIA 사본 주소 차단, 검색 4 초 간격), 캐시, `run_vertex` |
| `scripts/experiments/gaia_score.py` | scripts | GAIA 공식 `question_scorer` 이식(Apache-2.0)과 `FINAL ANSWER` 파싱(순수 함수) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_tools_bash.py` |
| 단위 | `tests/unit/test_tools_edit_file.py` |
| 단위 | `tests/unit/test_tools_glob.py` |
| 단위 | `tests/unit/test_tools_grep.py` |
| 단위 | `tests/unit/test_tools_list_dir.py` |
| 단위 | `tests/unit/test_tools_read_file.py` |
| 단위 | `tests/unit/test_tools_tools_loader.py` |
| 단위 | `tests/unit/test_tools_tools_registry.py` |
| 단위 | `tests/unit/test_tools_web_fetch.py` |
| 단위 | `tests/unit/test_tools_web_search.py` |
| 단위 | `tests/unit/test_tools_write_file.py` |
| 단위 | `tests/unit/test_scorecard_gaia.py` |
| 통합 | `tests/integ/test_tools.py` |

**제약과 미구현**: 사용자 도구 파일은 `plugin.watch_files` 가 켜져 있을 때 다시 읽는다(plugins 기능). 에이전트 정의의 `tools` 로 골라 복사한 레지스트리는 재시작해야 새 도구를 본다. GAIA 데이터는 Hugging Face `gaia-benchmark/GAIA` 의 `2023/validation/metadata.parquet`(접근 승인 필요)를 받아 `uvx --with pyarrow` 로 `~/.ash/benchmarks/gaia/validation.jsonl` 로 바꾼다. 데이터셋 조건(공개 웹에 다시 올리지 않기)에 따라 문항과 정답은 저장소, 문서, 로그에 남기지 않는다. DuckDuckGo 는 연속 검색 7 번쯤에서 막혀(202, 이어서 403) 검색을 한 줄로 세우고 4 초 간격을 둔다. `web_fetch` 는 주소를 확인한 뒤 httpx 가 다시 DNS 를 조회해 DNS rebinding 은 막지 못한다(`# ponytail`). 컨테이너 안 서비스나 사설망 페이지는 web_fetch 로 읽을 수 없다. `bash` 의 환경변수 허용 목록은 고정이라 모델이 돌리는 CLI 가 다른 변수(예: `GH_TOKEN`)를 써야 하면 설정으로 빼야 한다(`# ponytail`). stdio MCP 서버는 정의의 `env` 가 없으면 백엔드 env 를 그대로 받는다(사용자가 고른 서버 코드라 허용 목록을 두지 않는다).

---

### turn_detach: 오래 걸리는 턴 떼어 내기(Dual-Channel)

**설명**: 보통의 대화는 코어 모델(메인 모델)이 그 자리에서 답한다. 사람이 HUD 에서 기다리는 턴이 `proactive.detach_after_sec`(기본 7.5초)를 넘기면, 작은 모델(사고 모델)이 요청과 진행 상황(부른 도구, 흘린 글)을 보고 그 에이전트 말투로 쓴 선응답 한두 문장으로 턴을 닫는다. 코어 모델은 같은 턴을 뒤에서 이어 돌고, 끝나면 그 답을 대화에 그 에이전트의 말로 남기고 알린다. 그동안 사용자는 같은 에이전트와 계속 대화한다. 모든 에이전트에 같다(에이전트 정의와 도구와 무관하다). 사고가 요청 전에 미리 오래 걸린다고 봤으면(`needs_background`, 사고 타이밍이 before 나 race 일 때만) 시간을 기다리지 않고 사고의 filler 로 바로 떼어 낸다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| ws `user_message`, 턴이 7.5초 안에 끝남 | 지금과 같다 |
| ws `user_message`, 7.5초에 답을 쓰는 중 | 떼어 내지 않고 그 자리에서 끝까지 답한다. 글이 2초 동안 멎거나 도구로 넘어가면 그때(2초 간격으로 확인) 아래처럼 떼어 낸다. 쓰다 만 답 뒤에 같은 답이 다시 오지 않게 한다 |
| ws `user_message`, 글 없이 턴이 7.5초를 넘김 | 그 순간 스트림에 선응답이 붙고 `agent_end{final_message: 선응답}` 으로 턴이 닫히며 입력이 풀린다. 선응답은 4초(`detach_after_sec - ack_lead_sec`)에 쓰기 시작하고, 7.5초까지 못 쓰면 고정 문장 `시간이 조금 걸리는 작업이라 뒤에서 이어서 할게요. 끝나면 바로 알려 드릴게요.` 를 쓴다. 열린 HUD 전부에 `background_tasks` 가 가 리액터 위와 좌우에 별이 뜨고(마우스를 올리면 옆에 `<에이전트> · <요청>`), FLOW 작업 표에 `background` 작업이, FLOW 의 AGENT MAP 과 그래프에 `background` 위임(받는 쪽 `background:<에이전트>`, 화면 이름 "뒤에서 이어 하기")이 진행 중으로 생긴다 |
| 뒤에서 돈 턴이 끝남 | 그 턴의 메시지(도구 호출과 결과, 답)가 대화 기록 끝에 남고 `proactive_message{kind:"answer"}` 가 대화에 붙으며 외부 알림 채널로도 간다. 별은 한 번 밝아졌다 사라진다(실패면 붉게) |
| 뒤에서 도는 턴의 승인 요청 | 그 세션의 승인 창으로 간다. 다른 세션을 보고 있으면 승인 대기 띠(`approval_waiting`) |
| 에이전트 사이 위임(`ask_agent`), 스케줄, Focus | 떼어 내지 않는다. 답을 받아 써야 하는 쪽이라 끝까지 기다린다 |

**처리 흐름**: `ws_tasks.run_prompt` 가 `AgentSession.prompt(detach=True)` 로, `ProactivityCore.plan_request` 가 사고 프레임의 미리 본 계획을 주고, `TurnDetach.run` 이 턴(`run_main`)과 시계를 함께 돌린다. 시간이 됐을 때 답을 쓰는 중(`TurnChannel.writing`)이면 글이 멎을 때까지 미루고, 그다음 `AckWriter` 가 쓴 선응답으로 `TurnChannel.detach()` 가 그 턴의 이벤트를 화면에서 떼고, 세션의 `_hand_off` 가 선응답을 스트림과 기록에 남기고 바쁨을 푼다. 뗀 턴의 메시지도 루프가 만드는 대로 그 턴의 `turn_id` 로 기록에 남는다. 떼어 낸 순간부터 선응답이 기록될 때까지는 기록을 멈춰(`channel.recordable`) 선응답이 늘 그 턴의 메시지 앞에 온다. `_finish_background` 는 턴이 끝나면 `answer` 와 `background_task` 이벤트를 내고, 답이 없으면(멈춤, 실패, 빈 답) 그 문구를 같은 턴으로 남긴다. `BackgroundBoard` 가 그 이벤트로 FLOW 작업과 HUD 별 목록을 갱신한다.

**설정**: `ASH_PROACTIVE__DETACH_AFTER_SEC`(기본 7.5, 0 이면 끔), `ASH_PROACTIVE__ACK_LEAD_SEC`(기본 3.5. gpt-4o-mini 가 선응답에 2.6초 걸렸다). 먼저 말 걸기(`proactive.enabled`, 에이전트 정의의 `proactive`)와 상관없이 모든 에이전트에 쓴다(먼저 말 걸기를 끈 에이전트도). `thought.enabled` 가 꺼져 있으면 선응답은 늘 고정 문장이다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/turn/turn_detach.py` | core | 턴과 시계를 함께 돌려 제때 끝나면 답, 넘기면 선응답과 함께 `Detached` |
| `src/ash_industry/agent_layer/turn_channel.py` | agent_layer | 한 턴의 이벤트 길. 떼어 내기 전에는 화면으로, 뗀 뒤에는 보내지 않음. 진행 상황 요약. 턴 id 와 선응답 전 기록 멈춤(`recordable`) |
| `src/ash_industry/agent_layer/thought/ack_writer.py` | agent_layer | 작은 모델로 선응답 쓰기, 지시문 자르기, 출력 다듬기, 고정 문장 |
| `src/ash_industry/agent_layer/harness.py` | agent_layer | 다음 턴용 중단 신호를 새로 두고 뗀 턴을 `background_turns` 에 올려 다음 턴의 맥락에서 뺀다(`detach_foreground`) |
| `src/ash_industry/core/session.py` | core | `prompt(detach)`, 선응답으로 턴 닫기(`_hand_off`), 뒤 턴의 답 남기기와 알림(`_finish_background`) |
| `src/ash_industry/core/proactive/proactive_core.py` | core | 사고가 미리 본 요청 계획(`plan_request`) |
| `src/ash_industry/app/agent_profile.py` | app | 에이전트 설정으로 `TurnDetach` 조립(`turn_detach`) |
| `src/ash_industry/ui/web/background_board.py` | ui | 도는 작업 목록, FLOW 작업 기록, `background_tasks` 방송 |
| `src/ash_industry/ui/web/static/app/task-stars.js` | ui | 리액터 둘레의 작업 별. 자리는 작업 id 로 정하고, 누르면 그 세션으로 이동 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_turn_turn_detach.py` |
| 단위 | `tests/unit/test_turn_turn_channel.py` |
| 단위 | `tests/unit/test_turn_ack_writer.py` |
| 단위 | `tests/unit/test_web_hud_background_board.py` |
| 단위 | `tests/unit/test_agent_registry_agent_profile.py`(먼저 말 걸기를 끈 에이전트도 떼어 내기를 갖는다) |
| 통합 | `tests/integ/test_turn_detach.py`(선응답으로 닫힘, 쓰는 중인 답은 떼지 않고 한 번만 보임, 그동안 다음 말에 답함, 끝난 답의 기록 순서, HUD 의 별과 답) |
| 통합 | `tests/integ/test_proactive.py`(사고가 미리 길다고 본 턴은 filler 로 바로 떼어 냄) |

**제약과 미구현**: 백엔드가 재시작되면 뒤에서 돌던 턴은 그때까지 한 것만 기록에 남고 이어 돌지 않으며 FLOW 에 멈춘 작업으로 남는다. 결과 없는 도구 호출은 다음 턴이 중단으로 모델에 알린다(agent_loop). 뒤에서 도는 턴은 별 메시지의 멈추기(`background_stop`)로 멈춘다(`abort` 는 지금 대화 턴만 멈춘다). 뗀 턴의 도구 호출과 결과는 바로 기록에 남지만 턴이 끝날 때까지 다음 턴의 맥락에서 빠지므로, 그 사이 다음 턴의 모델은 그 작업이 무엇을 했는지 선응답만 보고 안다. 화면 이력과 내보내기에는 그 턴이 적은 데까지가 마지막 항목 자리에 보인다. 한 세션에서 동시에 뒤에서 도는 턴의 수에 상한이 없다. 답을 쓰다가 2초 넘게 멎은 턴은 떼어 내므로 그 앞부분이 끝난 답과 겹쳐 보인다.

### polish: 답 윤문

**설명**: HUD 대화에서 끝난 답을 작은 모델이 윤문 규칙 글로 다듬어 화면의 말풍선만 바꾼다. 사용자는 원문을 바로 읽고 2~12초 뒤 다듬은 글을 본다. 모든 에이전트에 쓰며, 에이전트마다의 개성(`persona`)과 업무 지시(`system_prompt`)가 윤문 규칙보다 앞선다. 호칭, 말투, 농담, 정해 둔 답 형식은 윤문해도 남는다. 기본은 켜짐이고 내장 규칙을 쓴다. 프로필이 자기 규칙 글을 둘 수 있다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| HUD 대화의 답이 끝남(400자 이상 6000자 이하, 코드 블록 절반 이하) | 답은 그대로 나가고, 뒤이어 `reply_polished{original, text}` 가 온다. 말풍선이 다듬은 글로 바뀌고 `원문 보기` 버튼이 붙는다. 그 답의 마지막 줄을 보이던 리액터 캡션도 바뀐다 |
| 뒤로 넘긴 턴(`turn_detach`)의 답 | 끝난 답을 같은 방식으로 윤문한다. 선응답은 윤문하지 않는다 |
| 윤문본에 원문에 없는 숫자, 코드, 주소, 경로, 서식이 있거나, 코드 블록이 달라졌거나, 1.2배보다 길어짐 | 버린다. 화면은 원문 그대로다 |
| 모델 실패, 60초 초과, 출력이 잘림, 고칠 곳 없음 | 원문 그대로다 |
| 멈춘 답, 위임(`ask_agent`), 스케줄, Focus, 먼저 건넨 말 | 윤문하지 않는다 |

**처리 흐름**: `AgentSession._prompt` 와 `_finish_background` 가 답을 내보낸 뒤 `_spawn_polish` 로 `ReplyPolisher.polish` 를 뒤에서 돌린다. `worth_polishing` 으로 고르고, 에이전트 특성과 규칙 글을 시스템 프롬프트로 모델을 한 번 부르고, `clean_polished` 와 `rejection` 을 지나면 `ReplyPolishedEvent` 를 낸다. 화면은 `original` 로 끝나는 가장 최근 말풍선을 찾아 바꾼다.

**설정**: `ASH_POLISH__ENABLED`(기본 true), `RULES_FILE`(비우면 내장 규칙. 상대 경로는 프로필 설정 파일 옆, 머리의 `---` 블록은 뗀다), `SKIP_AGENTS`(뺄 에이전트 id), `PROVIDER`, `MODEL`(비우면 그 에이전트의 모델), `MIN_CHARS`, `MAX_CHARS`, `MAX_CODE_RATIO`, `TIMEOUT_SEC`. 적은 규칙 파일이 없으면 경고를 남기고 내장 규칙을 쓴다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/polish/polish_rules.py` | agent_layer | 윤문할 답 고르기, 출력 다듬기, 버릴 이유(순수) |
| `src/ash_industry/agent_layer/polish/default_rules.py` | agent_layer | 내장 윤문 규칙 글 |
| `src/ash_industry/agent_layer/polish/reply_polisher.py` | agent_layer | 지시문과 모델 호출. 실패는 None |
| `src/ash_industry/app/agent_profile.py` | app | 에이전트마다 `ReplyPolisher` 조립(`reply_polisher`), 개성과 업무 지시(`traits`) |
| `src/ash_industry/core/session.py` | core | 답이 나간 뒤 윤문을 띄우고 이벤트 내기 |
| `src/ash_industry/ui/web/static/app/messages.js` | ui | 말풍선 바꾸기와 `원문 보기`(`replaceReply`) |
| `src/ash_industry/ui/web/static/app/shell.js` | ui | 리액터 캡션 바꾸기(`replaceLive`) |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_polish_polish_rules.py` |
| 단위 | `tests/unit/test_polish_reply_polisher.py` |
| 단위 | `tests/unit/test_agent_registry_agent_profile.py`(에이전트마다의 특성이 규칙보다 앞, 뺀 에이전트, 내장 규칙, 끄기) |
| 통합 | `tests/integ/test_polish.py`(답이 먼저, 기록은 원문, 뒤로 넘긴 답, 위임은 윤문 안 함) |

**제약과 미구현**: 윤문본은 저장하지 않아 새로 고치거나 세션을 바꿨다 오면 원문이 보인다. 음성은 원문을 읽는다. 외부 알림도 원문이다. 숫자와 코드는 코드가 확인하지만 단정 강도("대개", "~할 수 있다")는 모델 지시로만 지킨다. 400자가 넘는 답마다 모델을 한 번 더 부른다.

### usermodel: 사용자 모델

**설명**: 누적 기억을 LLM 으로 증류해 안정적인 사용자 모델을 만들고, 사고 프롬프트에 블록으로 싣는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `/usermodel` | 지금 사용자 모델 |
| `/usermodel build` | 최근 기억으로 갱신(실패하면 이전 모델 유지), `~/.ash/user_model.json` 스냅샷 |

**처리 흐름**: `usermodel_cmd` 에서 `UserModelBuilder` 로, `MemoryService` 최근 기억 조회, LLM 증류, `usermodel_store` 저장 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/agent_layer/usermodel/builder.py` | agent_layer | 기억을 사용자 모델로 증류 |
| `src/ash_industry/agent_layer/usermodel/usermodel_store.py` | agent_layer | 메모리, JSON 파일 저장소 |
| `src/ash_industry/agent_layer/usermodel/usermodel_types.py` | agent_layer | 사용자 모델과 프롬프트 블록 변환 |
| `src/ash_industry/core/slash/usermodel_cmd.py` | core | `/usermodel` 핸들러 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_usermodel_builder.py` |
| 단위 | `tests/unit/test_usermodel_usermodel_cmd.py` |
| 단위 | `tests/unit/test_usermodel_usermodel_store.py` |
| 단위 | `tests/unit/test_usermodel_usermodel_types.py` |
| 통합 | `tests/integ/test_usermodel.py` |

**제약과 미구현**: 없음.

---

### voice: 음성

**설명**: 서버 STT(faster-whisper)와 TTS(Piper, Supertonic, Qwen3-TTS), 브라우저 Web Speech 위임, 마크다운을 읽을 문장으로 바꾸기, main 의 영어 음성용 번역, 미리 녹음한 읽기 문구, 웨이크워드 감지를 제공한다. 영어 말투와 고정 문장(`voice.english_style`, `english_fallback`, `english_unclear`), 웨이크워드 모델 파일(`voice.wake_model_file`), whisper 표기 힌트(`voice.whisper_hotwords`)는 설정으로 정한다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| ws `voice_tts_request{text, id, source, part, full_text, stream}` | `voice_tts_audio`(조각 스트림 가능). 서버 TTS 가 없으면 빈 `data` 로 브라우저가 읽는다 |
| ws `voice_stt_submit{data, mime, sample_rate}` | `voice_stt_result`. 말소리가 `voice.command_max_sec`(기본 12초)보다 길거나 글이 `voice.command_max_chars`(기본 120자)보다 길면 에이전트에게 한 말이 아니라 주변 대화(회의)로 보고 `ambient` 와 앞 80자 `heard` 만 보내며 아무 말도 하지 않는다(확신도보다 먼저 본다). 문장이 하나도 안 나오면(소음만 녹음) `silent` 만 보내고 되묻지 않는다. 확신도가 낮으면 `unclear` 와 되묻는 말. whisper 는 한국어와 영어 중 감지한 언어로 받아 적고(그 밖으로 감지되면 둘 중 확률이 높은 쪽으로 다시), 말 끝 무음은 VAD 로 잘라 낸다 |
| ws 바이너리 프레임(16kHz PCM) | 점수가 임계치 이상이면 `voice_wake{score}`. `voice.wake_names`(예: `자비스,jarvis`)를 적으면 점수 `voice.wake_candidate_threshold`(기본 0.2)부터 후보로 보고, 앞뒤 2초를 서버 STT 로 받아 적어 이름이 있을 때만 보낸다. 받아 적지 못하면(서버 STT 없음, 실패, 3초 초과) 점수가 `voice.wake_threshold`(0.5) 이상일 때 보낸다 |
| "조용히 해", "그만", "shut up" 같은 멈추라는 말(말, 타이핑, 읽는 중에 한 말) | 에이전트에 넘기지 않고 `hush_changed{on:true}` 를 열린 HUD 전부에 보낸다. 읽던 것을 끊고, 다시 듣지 않고, 성찰(먼저 말하기)을 쉰다. 하던 작업은 이어 하고 답은 화면에만 보인다. 이름을 부르거나 듣기를 직접 켜면 풀린다. `voice.hush_path`(기본 `~/.ash/hush.json`)에 남아 재시작해도 이어지고, 같은 말을 두 번 해도 같다 |
| ws `voice_stt_submit{followup:true}` | 답을 읽고 스스로 이어 들은 말. 에이전트에게 한 말이 아니면 답하지 않고 `voice_stt_result{aside:true, why}` 로만 알리고 다시 듣는다. 이름이 들어 있으면 늘 받는다. 등록한 목소리와 닮은 정도가 0.25 보다 낮으면 `voice`, 로컬 모델(`voice.addressee_model`)이 남에게 했거나 혼잣말이라고 하면 `content`. 모델이 2초 안에 답하지 못하면 받는다. 부르거나 눌러서 한 말, 승인과 Focus 중의 말은 가리지 않는다. `voice.addressee_enabled` 로 끈다 |
| `PUT`, `DELETE /api/voice/voiceprint` | 본인 목소리 등록과 삭제. 소리는 저장하지 않고 특징 숫자만 `voice.voiceprint_path`(기본 `~/.ash/voiceprint.json`, 권한 600)에 둔다. 다시 등록하면 바꾸고, 두 번 지워도 같다 |
| ws `voice_overhear{on}` | 읽거나 말로 시작한 요청에 답하는 동안 화면이 켠다. 켜져 있을 때만 말소리 토막(4초까지)을 받아 적어 멈추라는 말인지 본다. 아니면 버리고, 소리와 글은 저장하지도 로그에 남기지도 않는다 |
| 곁에서 듣기 시험 운전(`voice.overhear_enabled`, 기본 꺼짐) | 부르지 않은 동안 들린 말을 서버 STT 로 받아 적어 최근 3분(12줄)만 메모리에 둔다. 들은 즉시 로컬 모델(`voice.overhear_model`)이 열린 약속, 앞으로 30일의 캘린더 일정과 견주어 말할 일이 있는지 정하고, 하려던 말을 소리 없이 HUD 카드에만 남긴다. 이름을 부르거나 조용히 상태가 되면 들은 말을 버리고 판단을 멈춘다. 같은 약속이나 일정은 하루에 한 번만. 화면이 여럿이면 한 곳의 마이크만 듣는다 |
| 곁에서 듣다가 먼저 말하기(`voice.overhear_speak`, 기본 꺼짐) | 켜도 최근 표시 20개 중 18개 이상이 맞음일 때까지 잠겨 있고, 틀림이 쌓이면 다시 잠긴다. 풀리면 하려던 말을 듣고 있던 화면 하나에서만 읽는다. 하루 3번까지. 조용히 상태, `proactive.quiet_hours`, 답하는 중, Focus 중에는 말하지 않는다. 판단하는 사이 더 들은 말이 있으면 그것까지 넣어 다시 판단하고(세 번까지), 말소리가 0.8초 끊겨야 말한다. 틈이 없으면 카드에만 남긴다. 말한 것은 대화 기록에 한 턴으로 남고 폰과 Discord 로는 보내지 않는다. `speak_english` 가 켜져 있으면 말할 문장 하나가 번역하러 외부 모델로 나간다(들은 대화는 나가지 않는다). 읽은 뒤 한 번 답을 듣되 에이전트에게 한 말이 확실할 때만 받는다(`unasked`) |
| 곁에서 듣기 스스로 다듬기 | 틀림으로 표시한 서로 다른 약속이나 일정이 셋 이상 모이면 로컬 모델이 공통된 종류를 하나 고른다("집안일"). 과거 표시로 검사해 틀림의 절반 이상을 막고, 맞음은 하나도 막지 않고, 놓치면 손해가 큰 사실 12개 중 둘까지만 걸릴 때 카드에 제안한다. `적용` 을 눌러야 쓰고 `되돌리기` 로 뺀다. 규칙은 침묵을 늘리기만 한다. 소리 내어 말한 뒤 20초 안에 조용히 하라고 하면 표시가 없는 그 말을 틀림으로 적는다. 같은 틀림으로는 다시 제안하지 않는다 |
| `PUT /api/voice/overhear/rules/{rule_id}` | 규칙 승인(`active`), 버리기와 되돌리기(`off`). `voice.overhear_path` 옆의 `overhear_rules.json`(권한 600)에 둔다 |
| `GET /api/voice/overhear`, `PUT /api/voice/overhear/{item_id}` | 하려던 말 목록과 맞음, 틀림 표시. `voice.overhear_path`(기본 `~/.ash/overhear.json`, 권한 600)에 하려던 말, 근거, 표시만 최근 300개 남긴다. 들은 대화는 저장하지도 로그에 남기지도 않는다. 같은 표시를 두 번 보내도 같다 |
| `GET /api/voice/phrases/{name}` | 녹음 문구 wav |
| Web HUD 구체 클릭, 웨이크워드, 데스크톱 전역 단축키, HUD 단축키 `shortcuts.voice_start`(기본 `Ctrl+Shift+Enter`) | 음성 입력. 말로 시작하면 음성 대화가 열려 답을 읽고 다시 듣는다. 말이 없거나 타이핑하거나 읽기를 멈추면 끝난다. 서버가 `ambient` 를 돌려주면 대화를 끝내고 다시 듣지 않으며, 웨이크워드는 2분 쉰다(거듭되면 두 배씩, 최대 15분. 진짜 요청이 들어오면 바로 푼다). 회의 중 잘못 깨어나 남의 말에 답하고 그 반응에 또 답하던 되풀이를 막는다(11-17 실측) |
| 설정 `voice.stt_fallback`(기본 `whisper`) | `stt_provider` 가 browser 일 때 브라우저 인식이 없거나 `network` 같은 오류로 끝나면 화면이 녹음해 서버 STT 로 보낸다. 모델은 처음 받아 적을 때 불러온다 |

**처리 흐름**: `ws_tasks` 에서 `speech_text` 로 기호 제거와 금액 한글화, 필요하면 `english` 번역, `VoiceService` 가 `voice_registry` 로 고른 프로바이더 합성 또는 전사 순. 웨이크워드는 `ws_router` 에서 `EarService`, `WakeDetector`, 이름 확인(`VoiceService.spot`) 순. 멈추라는 말은 `is_hush` 가 판정하고 상태는 `WebState.set_hush` 가 바꾼다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/voice/voice_service.py` | voice | STT, TTS 파이프라인 |
| `src/ash_industry/voice/voice_registry.py` | voice | 이름으로 프로바이더 지연 생성 |
| `src/ash_industry/voice/voice_protocol.py` | voice | 프로바이더 기본 클래스(브라우저 위임) |
| `src/ash_industry/voice/speech_text.py` | voice | 마크다운을 읽을 문장으로 |
| `src/ash_industry/voice/english.py` | voice | 한국어 글을 짧은 영어 구어체로 |
| `src/ash_industry/voice/phrases.py` | voice | 읽기 문구 폴더 로드 |
| `src/ash_industry/voice/wake.py` | voice | 웨이크워드 감지기 |
| `src/ash_industry/voice/ear_service.py` | voice | 연결 하나의 마이크 소리에서 이름과 멈추라는 말 알아듣기 |
| `src/ash_industry/voice/speech_segment.py` | voice | PCM 프레임에서 말소리 토막 자르기(음량 기준) |
| `src/ash_industry/voice/addressee_service.py` | voice | 이어 들은 말이 에이전트에게 한 말인지 목소리와 내용으로 가리기 |
| `src/ash_industry/voice/speaker_service.py` | voice | 본인 목소리 등록, 비교, 삭제 |
| `src/ash_industry/voice/voiceprint_store.py` | voice | 목소리 특징 숫자 파일(본인만 읽기) |
| `src/ash_industry/voice/providers/speaker_onnx.py` | voice | 녹음에서 목소리 특징 뽑기(WeSpeaker ONNX) |
| `src/ash_industry/voice/overhear_service.py` | voice | 곁에서 들은 말을 잠깐 모아 판단에 넘기고 하려던 말 남기기 |
| `src/ash_industry/voice/overhear_judge.py` | voice | 말할 일이 있는지 네 번 나눠 묻기(고르기, 이미 아는지, 필요한지, 쓰기) |
| `src/ash_industry/voice/overhear_gate.py` | voice | 말하기 잠금과 하루 횟수(순수) |
| `src/ash_industry/voice/overhear_rules.py` | voice | 틀림 표시에서 말하지 않을 종류를 제안하고 검사하기 |
| `scripts/experiments/overhear_bench.py`, `overhear_cases.json`, `overhear_rules_bench.py` | scripts | 말할지 침묵할지와 규칙 제안을 모델별로 재기. 수치는 `docs/measurements.md` |
| `scripts/experiments/addressee_bench.py`, `addressee_cases.json` | scripts | 나에게 한 말인지 가리기를 모델별로 재기 |
| `src/ash_industry/voice/overhear_store.py` | voice | 하려던 말과 맞음, 틀림 파일(본인만 읽기) |
| `src/ash_industry/app/overhear_facts.py` | app | 견줄 사실(열린 약속, 캘린더 일정) 모으기 |
| `src/ash_industry/ui/web/router/overhear_router.py` | ui | 곁에서 듣기 REST |
| `src/ash_industry/ui/web/static/app/overhear.js` | ui | 곁에서 듣기 카드 |
| `src/ash_industry/model_layer/local_model.py` | model_layer | 로컬 Ollama 모델에서 짧은 답 받기 |
| `src/ash_industry/voice/hush.py` | voice | 멈추라는 말과 이름 판정(순수), 조용히 상태 파일 |
| `src/ash_industry/voice/providers/browser.py` | voice | 브라우저 위임 프로바이더 |
| `src/ash_industry/voice/providers/whisper.py` | voice | faster-whisper STT |
| `src/ash_industry/voice/providers/piper.py` | voice | Piper TTS |
| `src/ash_industry/voice/providers/supertonic.py` | voice | Supertonic-3 TTS |
| `src/ash_industry/voice/providers/qwen.py` | voice | Qwen3-TTS, 실패하면 Piper |
| `src/ash_industry/ui/web/router/voice_router.py` | ui | 읽기 문구 wav REST |
| `src/ash_industry/ui/web/static/voice.js` | ui | `VoiceManager` |
| `src/ash_industry/ui/web/static/app/voice-ui.js` | ui | 음성 입출력 배선과 음성 대화(말로 이어 가기) 흐름, 듣기와 읽기 멈춤 단축키(`voice_start`, `voice_stop`) |
| `src/ash_industry/ui/web/static/app/phrases.js` | ui | 읽기 문구 재생 |
| `src/ash_industry/ui/web/static/app/wake.js` | ui | 웨이크워드 오디오 송신 |
| `src/ash_industry/ui/web/static/wake-worklet.js` | ui | 80ms PCM 캡처 AudioWorklet |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_voice_english.py` |
| 단위 | `tests/unit/test_voice_phrases.py` |
| 단위 | `tests/unit/test_voice_piper.py` |
| 단위 | `tests/unit/test_voice_qwen.py` |
| 단위 | `tests/unit/test_voice_speech_text.py` |
| 단위 | `tests/unit/test_voice_supertonic.py` |
| 단위 | `tests/unit/test_voice_voice_protocol.py` |
| 단위 | `tests/unit/test_voice_voice_registry.py` |
| 단위 | `tests/unit/test_voice_voice_service.py` |
| 단위 | `tests/unit/test_voice_wake.py` |
| 단위 | `tests/unit/test_voice_ear_service.py` |
| 단위 | `tests/unit/test_voice_speech_segment.py` |
| 단위 | `tests/unit/test_voice_hush.py` |
| 단위 | `tests/unit/test_voice_addressee_service.py` |
| 단위 | `tests/unit/test_voice_speaker_service.py` |
| 단위 | `tests/unit/test_voice_voiceprint_store.py` |
| 단위 | `tests/unit/test_voice_overhear_service.py` |
| 단위 | `tests/unit/test_voice_overhear_judge.py` |
| 단위 | `tests/unit/test_voice_overhear_gate.py` |
| 단위 | `tests/unit/test_voice_overhear_rules.py` |
| 단위 | `tests/unit/test_voice_overhear_store.py` |
| 단위 | `tests/unit/test_voice_overhear_facts.py` |
| 단위 | `tests/unit/test_model_local_model.py` |
| 단위 | `tests/unit/test_voice_whisper.py` |
| 통합 | `tests/integ/test_voice.py` |

**제약과 미구현**: 곁에서 듣기는 말해야 할 때의 절반 남짓을 놓친다(새 사례 7개 중 3개만 말함, 침묵할 17개 중 1개에 끼어듦). 스스로 다듬기는 말하지 않을 종류만 배운다. 들은 대화를 저장하지 않아 때가 틀린 경우나 말했어야 하는데 놓친 경우는 배우지 못한다. 약속과 일정에 없는 일은 알 수 없고, 텔레비전 소리와 사람 말을 가르지 않는다. 이어 듣기에서 짧은 요청("식비만 따로", "누구랑이더라")을 남에게 한 말로 보고 넘길 때가 있다(새 사례 21개 중 4개). 이름을 붙여 다시 말하면 받는다. 브라우저 인식(`stt_provider=browser`)에는 녹음이 없어 가리지 않는다. 등록한 목소리와 비슷한 사람은 목소리로 거르지 못하고 내용으로만 가린다. 수치와 조건은 `docs/measurements.md`. 이름을 부르고 깰 때까지 확인에 약 1.1초(끝소리 0.3초, 받아 적기 0.8초)가 든다. 확인은 합성 음성으로 쟀고(2026-12-26, whisper small, 이름이 든 36개를 모두 알아보고 다른 말 36개는 하나도 이름으로 보지 않음) 실제 목소리로는 재지 않았다. 지금 `jarvis.onnx` 는 한국어 합성 음성의 "자비스" 45개 중 1개에만 0.5 를 넘었다. 재학습 전에는 영어 발음으로 불러야 한다. 읽는 중의 말소리는 음량으로 잘라, 스피커 소리가 크게 새면 늦게 알아듣는다(`# ponytail`). 영어 문장 나누기가 약어 마침표에서도 나뉜다(`# ponytail`). 웨이크워드는 설정한 모델(`voice.wake_model_file`)의 낱말만 알아듣고 16kHz AudioContext 를 쓸 수 있는 브라우저에서만 돈다. 읽기가 겹치면 소리가 겹친다(`docs/view_spec.md`). 에어팟에서 승인 되읽기 확인이 남아 있다(`TODO.md`).

---

### upload: 채팅 첨부

**설명**: HUD 입력 독에서 고른 파일을 `uploads/`(호스트 폴더, 24시간 보관)에 내용 해시 이름으로 저장하고, 보낸 메시지 끝에 경로 안내를 붙여 에이전트가 문서 도구나 미디어 도구로 열게 한다. 이미지는 이번 턴 모델 호출에 그림으로도 붙는다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| 📎, 끌어다 놓기, 붙여넣기(Ctrl+V, Cmd+V) | `POST /api/uploads` 로 `uploads/<sha256 12자>-<정리한 이름>` 에 저장. 50MB 까지, 형식 무관. 같은 내용은 파일 하나 |
| 시간이 지남 | 마지막으로 올린 뒤 `ASH_DOCS__UPLOAD_TTL_HOURS`(기본 24)시간이 지난 첨부를 지운다. 백엔드 기동 때, 1시간마다, 업로드할 때 확인한다. 같은 파일을 다시 올리면 기한을 다시 센다. 지운 첨부의 id 로 보내면 그 첨부는 빠진다 |
| `user_message{attachments:[id]}` | 메시지 끝에 `[첨부] <이름> | 경로 uploads/... (문서 폴더 기준) | <kind> | <크기>` 줄. 글 없이 첨부만 보내도 된다 |
| 업로드 실패 | 모델을 부르지 않고 화면이 에이전트 말풍선으로 이유를 바로 말한다. 실패한 첨부를 빼기 전에는 보내지 않고 쓴 글은 입력창에 남는다 |
| 이미지(png, jpeg, webp, gif, 5MB 이하) | 이번 턴 모델 호출의 마지막 사용자 메시지에 그림으로 붙는다. 기록에는 글만 남는다 |

**처리 흐름**: `attachments.js` 가 올리고 칩을 그린 뒤 `composer.js` 가 id 를 보낸다. `ws_router` 가 `UploadStore.find` 로 실제 파일만 골라 `describe` 글을 붙이고 이미지를 `ImageContent` 로 만들어 `run_prompt`, `AgentSession.prompt(images=)`, `AgentHarness.run(images=)` 의 `with_images` 로 넘긴다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/app/upload_store.py` | service | 이름 정리, 해시 이름 저장, id 로 찾기, 그림으로 넘길 이미지 |
| `src/ash_industry/ui/web/router/upload_router.py` | ui | `POST /api/uploads`(받는 도중 50MB 넘으면 413) |
| `src/ash_industry/ui/web/router/ws_router.py` | ui | `attachments_of`, `images_of`, 첨부 안내 붙이기 |
| `src/ash_industry/agent_layer/harness.py` | agent | `with_images`: 마지막 사용자 메시지에 그림을 붙인 새 목록 |
| `src/ash_industry/ui/web/static/app/attachments.js` | ui | 📎, 끌어다 놓기, 붙여넣기, 업로드, 칩과 이미지 썸네일 |
| `src/ash_industry/ui/web/static/app/composer.js` | ui | 첨부와 함께 보내기, USER 말풍선의 `📎 이름` |
| `src/ash_industry/ui/web/web_lifecycle.py` | ui | 기동 때와 1시간마다 `UploadStore.purge` |
| `docker-compose.yml` | 설정 | 호스트 `ASH_UPLOAD_DIR`(기본 `~/.ash/uploads`)를 백엔드와 ash-mcp 의 `/data/documents/uploads` 에 마운트. 백엔드가 쓰는 곳은 이것뿐 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_upload_upload_store.py` |
| 단위 | `tests/unit/test_agent_loop_harness.py`(`with_images`) |
| 통합 | `tests/integ/test_upload.py` |

**제약과 미구현**: 24시간이 지나 지운 첨부는 대화 기록에 경로만 남아 에이전트가 다시 열지 못한다. 남겨야 할 파일은 에이전트에게 문서 폴더로 옮겨 달라고 한다(문서 에이전트의 쓰기 도구). `ASH_UPLOAD_DIR` 을 `/tmp` 아래로 두지 않는다. macOS 가 폴더를 지우면 컨테이너를 다시 만들 때까지 업로드가 500 으로 실패한다. Ollama, vLLM 프로바이더는 그림을 버린다. 올린 파일 내용은 신뢰하지 않는 입력이다.

---

### web_hud: Web HUD

**설명**: FastAPI 앱이 정적 HUD 셸(리액터 캔버스, 입자 구, 카드, 입력 독)과 REST, WebSocket 라우터를 묶어 띄우고, 기동 때 첫 세션, 스케줄러, 성찰 daemon, 외부 폴러, 확장 파일 감시를 켠다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `ash-industry [--host] [--port]` | uvicorn 으로 Web HUD 기동(기본 `127.0.0.1:7777`, `cli`) |
| 헤더 `HUD` / `FLOW` / `SET`, `Esc` | 화면 전환. 고른 화면은 이 브라우저에 기억한다. `Esc` 는 HUD 로 |
| HUD 단축키(SET 의 단축키 묶음) | 듣기 토글, 읽기 멈춤, 이전, 다음 에이전트. 설정과 규칙은 settings 절 |
| `/` 화면 | HUD 셸, 접속하면 `default` 세션(main) |
| 종료 | 세션마다 공고화와 저장 |

**처리 흐름**: `cli_startup` 에서 `build_app` 과 `server.create_app` 으로, `web_lifecycle` 기동, 라우터 등록, `StaticFiles` 셸 서빙 순.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/ui/web/server.py` | ui | FastAPI 앱 조립과 인증 미들웨어 |
| `src/ash_industry/ui/web/startup.py` | ui | uvicorn 실행 |
| `src/ash_industry/ui/web/web_lifecycle.py` | ui | 기동과 종료 |
| `src/ash_industry/ui/web/static/index.html` | ui | HUD 셸 |
| `src/ash_industry/ui/web/static/styles.css` | ui | 스타일 |
| `src/ash_industry/ui/web/static/hud.js` | ui | 리액터 캔버스(링, 눈금, 별) |
| `src/ash_industry/ui/web/static/sphere.js` | ui | three.js 입자 구 |
| `src/ash_industry/ui/web/static/sw.js` | ui | 셸 프리캐시와 오프라인 폴백 |
| `src/ash_industry/ui/web/static/manifest.json` | ui | PWA manifest 원본 |
| `src/ash_industry/ui/web/static/icons/` | ui | 앱 아이콘 |
| `src/ash_industry/ui/web/static/vendor/three/` | ui | three.js 벤더 파일 |
| `src/ash_industry/ui/web/static/app/main.js` | ui | HUD 진입점 |
| `src/ash_industry/ui/web/static/app/shell.js` | ui | 헤더 시각과 연결 점, 작업 상태, 캡션, ACTIVITY, 카드 접기, 드로어 |
| `src/ash_industry/ui/web/static/app/header.js` | ui | 헤더 가운데 묶음을 리액터 구체 중심에 맞춘다 |
| `src/ash_industry/ui/web/static/app/artifact.js` | ui | 큰 코드블록 아티팩트 패널 |
| `src/ash_industry/ui/web/static/app/view.js` | ui | `body[data-view]` 화면 전환과 카드가 빠지고 들어오는 전환 애니메이션 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_web_hud_adapter.py` |
| 단위 | `tests/unit/test_web_hud_logger.py` |
| 단위 | `tests/unit/test_web_hud_ws_tasks.py` |
| 통합 | `tests/integ/test_web_hud.py` |

**제약과 미구현**: 오른쪽 여백(헤더와 스테이지가 창보다 좁게 보임) 사용자 보고가 재현되지 않아 열려 있다(`TODO.md`). 입력창은 한 줄이다. 아티팩트 패널은 응답 하나에 코드블록 하나만 보인다(`docs/view_spec.md`).

---

### workflow: 에이전트 관계 그래프와 백그라운드 작업

**설명**: HUD `FLOW` 화면. 왼쪽 큰 카드는 에이전트 지식 그래프다. 최상위 에이전트를 허브로 두고, 그 에이전트만 가진 능력(세션이 쓰는 도구, 위임하는 sub-agent, Focus 영역, orchestrate)을 바깥쪽 세로 줄의 잎으로 두어 허브에서 직선으로 잇고, 여럿이 함께 쓰는 도구를 아래 상자에 두고 주인들과 잇는다. 잎이 많으면 그림이 자라고 휠과 끌기로 확대, 축소, 이동한다. 위임은 (부른 쪽, 받는 쪽) 쌍마다 하나의 간선(허브 사이는 맨 위 띠로 올라가는 아치)으로 그린다. 진행 중 위임은 흐르는 점선, 마지막 위임이 실패한 쌍은 빨간 선이다. 오른쪽은 지금 세션의 에이전트 지도다. 보는 세션의 에이전트가 뿌리 카드(이름, 모델, 마지막 턴이 읽은 토큰)이고, 그 세션에서 나간 위임이 오른쪽 열의 카드(상태 점, 맡긴 일, 받는 쪽, 걸린 시간, 받는 쪽이 쓴 토큰), 받는 쪽이 다시 맡긴 것은 다음 열이다. `ask` 카드를 누르면 받는 쪽 세션으로 간다. 아래는 스케줄, 성찰 daemon, 기억 정리, 외부 조회의 마지막 실행 표인데 기본으로 접혀 있고 머리줄에 개수와 실행 중, 실패 수만 보인다.

**입력과 결과**

| 입력 | 결과 |
|---|---|
| `GET /api/workflow?session=<id>` | `agents`, `subagents`, `capabilities`(도구마다 그 도구를 쓰는 에이전트, 한 에이전트만 가진 것이 먼저), `edges`(최근 위임 200개, 오래된 것부터. 간선마다 `session_id` 와 받는 쪽이 쓴 `tokens`. `workflow.backend=postgres` 면 기동 때 저장소에서 읽어 온 지난 위임도 든다), `root`(세션을 줬을 때. 그 세션의 에이전트, 모델, `context_tokens`) |
| `GET /api/jobs` | `jobs`(스케줄은 돈 적 없는 것도, 그 뒤에 다른 작업), `daemon`(성찰 주기 설정) |
| `GET`, `PUT /api/workflow/layout` | 그래프에서 옮긴 노드 자리 `nodes`(설치 하나에 하나, `~/.ash/workflow_layout.json`). PUT 은 통째로 바꾸고 `{}` 는 기본 배치로 |
| ws `workflow_changed{edge}` | 위임이 열리거나 닫힐 때 한 건 |
| ws `job_changed{job}` | 작업이 시작하거나 끝날 때 한 건 |

**처리 흐름**: 위임은 `SessionRegistry.on_open` 이 세션마다 구독한 이벤트를 `WorkflowTracker.observe` 가 읽는다. `ask_agent`, `agent_<이름>`, `orchestrate` 도구 호출의 시작과 끝, Focus `focus_panel` 의 busy 신호가 간선이 된다(부른 세션 id 를 간선에 적는다). 받는 쪽 세션(`peer-<부른 쪽>-<받는 쪽>`)의 턴이 끝나면 루프가 `agent_end` 에 그 턴의 사용량 합(`usage`)을 실어 보내고, tracker 가 그 세션으로 열려 있는 `ask` 간선에 토큰을 더한다(받는 쪽의 `agent_end` 가 부른 쪽의 `tool_execution_end` 보다 먼저 온다). 작업은 `SchedulerService._run`, `ExternalEventPoller.tick`(조회할 소스가 있을 때만), `web_lifecycle` 의 daemon 대상(성찰, 기억 정리)이 `JobBoard` 에 시작과 끝을 적는다. 바뀔 때마다 `WebState.broadcast_live` 로 열린 HUD 전부에 보내고 `WorkflowStore` 에 적는다(간선은 `edge_id`, 작업은 `job_id` 로 upsert). 기동 때 `WebLifecycle.start` 가 작업이 돌기 전에 저장소의 최근 간선 200개와 작업 기록을 읽어 와 `runs` 가 이어진다. 재시작 때 끝나지 않은 간선과 돌던 작업은 끝을 볼 수 없어 결과 모름으로 닫는다.

**구현 파일**

| 파일 | 층 | 역할 |
|---|---|---|
| `src/ash_industry/core/workflow/workflow_types.py` | core | `DelegationEdge`, `JobRecord`(`delivered`: 만든 결과를 건넸는가. 건넬 것이 없었으면 None) |
| `src/ash_industry/core/workflow/workflow_store.py` | core | 간선과 작업 기록 저장소 기본 클래스(메모리) |
| `src/ash_industry/core/workflow/workflow_postgres_store.py` | core | PostgreSQL 저장소(`ash_workflow_edges`, `ash_workflow_jobs`) |
| `src/ash_industry/core/workflow/workflow_tracker.py` | core | 세션 이벤트를 위임 간선으로 |
| `src/ash_industry/core/workflow/job_board.py` | core | 작업별 마지막 실행 기록과 변경 알림 |
| `src/ash_industry/core/workflow/workflow_layout_store.py` | core | 노드 배치 검증(`WorkflowLayout`)과 JSON 파일 저장(임시 파일 뒤 교체) |
| `src/ash_industry/ui/web/router/workflow_router.py` | ui | `GET /api/workflow`(에이전트별 능력 `capability_map` 포함), `GET`, `PUT /api/workflow/layout`, `GET /api/jobs` |
| `src/ash_industry/ui/web/static/app/workflow.js` | ui | SVG 그래프, 세션의 에이전트 지도(`mapTree` 가 간선을 세션과 받는 쪽 세션으로 잇는다), 접히는 작업 표 |
| `src/ash_industry/agent_layer/loop.py` | agent | 턴의 LLM 호출 사용량을 더해 `AgentEndEvent.usage` 로 |

**테스트**

| 종류 | 파일 |
|---|---|
| 단위 | `tests/unit/test_workflow_workflow_tracker.py` |
| 단위 | `tests/unit/test_workflow_job_board.py` |
| 단위 | `tests/unit/test_workflow_workflow_store.py` |
| 단위 | `tests/unit/test_workflow_workflow_layout_store.py` |
| 단위 | `tests/unit/test_workflow_workflow_postgres_store.py` |
| 통합 | `tests/integ/test_workflow.py` |

**제약과 미구현**: 기본(`in_memory`)이면 재시작할 때 그래프가 비고 `runs` 가 0 부터 다시 센다. postgres 백엔드도 간선은 최근 1000개까지만 남긴다. sub-agent 세션 안에서 다시 맡긴 위임은 보이지 않는다(그 세션은 Web 세션 목록 밖에서 만든다). 지도의 토큰은 받는 쪽 세션이 따로 있는 `ask` 에만 붙고 in-process sub-agent, orchestrate, Focus 는 시간만 보인다. 이 필드가 생기기 전의 간선은 세션을 몰라 지도에 안 나온다. 잎 줄이 길거나 허브가 많으면 그림이 커져 기본 배율에서 글자가 작아진다(휠로 확대한다). 공통 능력은 아래 상자에 줄지어 겹치지 않는다(`docs/view_spec.md`). `goal` 은 스케줄(`goal-<id>`)로만 보인다.

---

## 공통 모듈

여러 기능이 함께 쓰는 파일.

| 파일 | 역할 | 쓰는 기능 |
|---|---|---|
| `src/ash_industry/ash_config.py` | `settings.yaml`, env, `.env` 에서 읽는 전체 설정 | 전체 |
| `src/ash_industry/common/logger.py` | structlog 로거 설정. 출력 형식은 `LOG_FORMAT`(`console` 기본, `json`), 레벨은 `ASH_LOG_LEVEL`(기본 `INFO`) | 전체 |
| `src/ash_industry/core/session.py` | `AgentSession`: 보안, 플러그인, 스킬, 사고, proactive 를 묶어 한 턴과 성찰 실행 | 전체 |
| `src/ash_industry/agent_layer/agent_types.py` | 루프 이벤트, 실행 컨텍스트, 루프 설정 | 전체 |
| `src/ash_industry/app/app_assembly.py` | 기동 한 번의 조립 결과 | 전체 |
| `src/ash_industry/app/app_context.py` | 화면이 붙잡는 앱 단위 인프라 묶음 | 전체 |
| `src/ash_industry/app/app_services.py` | 세션 생성 때 넘기는 앱 단위 서비스 묶음 | 전체 |
| `src/ash_industry/app/infra_builder.py` | 도구, 메모리, 저장소, 보안, 스케줄러, proactive, 슬래시 명령 조립 | 전체 |
| `src/ash_industry/app/session_builder.py` | `AgentProfile` 과 서비스로 `AgentSession` 조립 | 전체 |
| `src/ash_industry/app/agent_profile.py` | 에이전트 한 명분 정체성, 모델, 사고와 proactive 설정 | agent_registry, thought, proactive |
| `src/ash_industry/core/tools/tools_registry.py` | `AshTool` 기반 클래스와 `ToolRegistry` | tools, mcp, extension, goal, scheduler, memory, task_pattern, multi_agent, agent_conversation, procedures |
| `src/ash_industry/core/slash/dispatcher.py` | 텍스트의 `/command` 를 핸들러로 실행하고 `/help` 제공 | 모든 슬래시 명령 기능 |
| `src/ash_industry/core/slash/ops_cmd.py` | `/sessions`, `/branch`, `/tools`, `/compact` 핸들러 | session, tools, memory |
| `src/ash_industry/model_layer/model_types.py` | 메시지, 콘텐츠 블록, 스트림 이벤트, 모델 설정 타입 | 전체 |
| `src/ash_industry/model_layer/model_registry.py` | 이름으로 LLM 프로바이더 등록과 조회 | 전체 |
| `src/ash_industry/model_layer/stream.py` | 프로바이더 스트리밍과 메시지 수집 | agent_loop, thought, openloop, journal, usermodel, procedures, memory, focus |
| `src/ash_industry/model_layer/providers/provider_base.py` | 프로바이더 기본 클래스 | agent_loop |
| `src/ash_industry/model_layer/providers/anthropic.py` | Anthropic 스트리밍(프롬프트 캐싱) | agent_loop |
| `src/ash_industry/model_layer/providers/openai.py` | OpenAI 스트리밍 | agent_loop |
| `src/ash_industry/model_layer/providers/ollama.py` | Ollama NDJSON 스트리밍. id 없이 온 도구 호출에는 `{이름}_{순번}` id 를 붙여, 같은 도구를 두 번 불러도 호출이 합쳐지지 않는다 | agent_loop |
| `src/ash_industry/model_layer/providers/vllm.py` | vLLM SSE 스트리밍 | agent_loop |
| `src/ash_industry/model_layer/embeddings.py` | 임베딩 프로바이더 | memory, openloop |
| `src/ash_industry/ui/ui_protocol.py` | 화면이 이벤트, 스트림, 승인, 오류를 받는 기본 어댑터 | web_hud |
| `src/ash_industry/ui/web/web_state.py` | Web 라우터가 같이 보는 실행 상태 | web_hud, focus, voice, notify, agent_conversation, thought, workflow |
| `src/ash_industry/ui/web/router/ws_router.py` | `/ws` 연결 수명과 메시지 분기 | agent_loop, approval, focus, proactive, thought, voice, notify |
| `src/ash_industry/ui/web/ws_tasks.py` | ws 메시지가 띄우는 프롬프트, STT, TTS, 분류 작업 | agent_loop, voice, thought, proactive |
| `src/ash_industry/ui/web/adapter.py` | 에이전트 이벤트를 연결 하나로 보내는 어댑터 | web_hud 의 모든 ws 이벤트 |
| `src/ash_industry/ui/web/session_registry.py` | Web 세션 생성, 조회, 삭제, 스케줄 결과를 건넬 세션 고르기 | session, scheduler, agent_registry, web_hud |
| `src/ash_industry/ui/web/session_relay.py` | 다른 세션 화면을 보고 있어도 놓치면 안 되는 결과물과 답을 열린 HUD 전부에 전달 | web_hud, session |
| `src/ash_industry/ui/web/router/creative_router.py` | `GET /api/creative/files/{path}`: 에이전트가 만든 영상, 음악, 이미지 파일 | web_hud, extension |
| `src/ash_industry/ui/web/web_schema.py` | REST 요청 본문 모델 | session, openloop, scheduler, notify |
| `src/ash_industry/ui/web/router/agenda_router.py` | `GET /api/agenda`, `POST /api/openloops/{loop_id}`, `POST /api/schedules/{name}` | openloop, scheduler, goal |
| `src/ash_industry/ui/web/router/tool_router.py` | `GET /api/tools`, `GET /api/slash-commands` | tools, 모든 슬래시 명령 기능 |
| `src/ash_industry/ui/web/static/app/api.js` | REST 호출과 접근 키 저장 | web_hud, policy, session, openloop, tools, agent_registry, voice |
| `src/ash_industry/ui/web/static/app/ws.js` | WebSocket 전송 | web_hud 전체 |
| `src/ash_industry/ui/web/static/app/events.js` | 서버 이벤트를 화면 변화로 | web_hud 전체 |
| `src/ash_industry/ui/web/static/app/messages.js` | CONVERSATION 메시지 DOM | agent_loop, thought, proactive, scheduler |
| `src/ash_industry/ui/web/static/app/markdown.js` | 의존 없는 마크다운 렌더 | agent_loop, focus, scheduler, proactive |
| `src/ash_industry/ui/web/static/app/composer.js` | 입력창, 슬래시 자동완성, Ctrl+K 중단 | agent_loop, 모든 슬래시 명령 기능, voice |
| `src/ash_industry/ui/web/static/app/agenda.js` | AGENDA 카드와 스케줄 알림 | openloop, scheduler, goal |
