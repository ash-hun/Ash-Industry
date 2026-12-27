---
sidebar_position: 6
title: Voice Interface
---

import InfoVoice from '@site/src/figures/info-voice.svg';
import FigureVoice from '@site/src/figures/voice.svg';
import FigureExpVoice from '@site/src/figures/exp-voice.svg';

# Voice Interface

Voice Interface는 Web HUD 와 데스크톱 앱에서 main 에게 말로 묻고 응답을 소리로 듣게 하는 VUI(Voice User Interface)다. 부르기, 듣기, 되묻기, 승인, 화면 밖으로 전하기까지 대화의 각 단계에 소리로 드나드는 입구를 붙여, 화면을 보지 않고 손을 쓰지 않는 상황에서도 묻고, 듣고, 승인까지 말로 끝낼 수 있게 하는 것을 지향한다.

<figure className="info-fig">
  <InfoVoice />
</figure>

## Voice Interface가 주목한 점

요리하다가 웨이크워드로 에이전트를 불러 "오늘 회의 몇 시야?" 라고 묻는 상황을 떠올려 보자. 기존의 Chatbot은 답을 화면에만 띄우므로 사용자는 손을 씻고 와서 읽어야 한다. 음성 읽기를 덧붙인 경우에도 답에 `**`, 표의 `|`, `70,000,000원` 같은 글이 섞여 있으면 그대로 읽어 줘서 알아듣기 어렵고, 작업 도중 "명령 X 를 실행할까요" 같은 승인 질문이 오면 결국 화면 앞으로 돌아와야 한다. 텍스트 응답에 TTS를 붙이는 것만으로는 말로 하는 소통이 완성되지 않는다. Ash Industry 는 부르기, 듣기, 되묻기, 승인까지 대화의 모든 단계를 말로 이어 갈 수 있도록 하고, 필요하면 사람에 가까운 영어 목소리로 응답하도록 설계했다.

### 어떤 기능을 가지고 있나요?

#### 기호를 지우는 곳은 서버 한 곳

- 마크다운 기호를 읽지 않게 하는 정리는 화면이 아니라 서버의 `speech_text` 한 함수가 한다. 함수는 두 번 거쳐도 결과가 같게 만들었다.
- 대안으로는 화면이 읽기 직전에 기호를 지우는 방식이 있었다.
- 음성은 서버 합성(Supertonic, Piper)과 브라우저 합성 두 길로 나가고, 디스코드 음성 채널로도 나간다. 화면에서 지우면 서버 합성과 디스코드 음성이 빠진다.

#### 멈춤은 "지금 재생" 과 "오는 중" 을 함께 끊는다

- 읽기 요청마다 `id` 를 붙이고 서버가 결과에 그대로 돌려주게 했다. `Esc` 를 누른 시점까지의 요청은 결과가 와도 버린다.
- 대안으로는 `Esc` 를 눌렀을 때 재생 중인 소리만 끊는 방식이 있었다.
- 그렇게 하면 합성을 기다리던 요청의 오디오가 몇 초 뒤 도착해 다시 말하기 시작한다.

#### 승인은 "들을 때까지" 듣는다

- 승인 창이 열려 있는 동안 읽기가 끝날 때와 인식이 끝날 때마다 다시 듣는다(최대 20번). 읽는 동안에는 듣지 않는다.
- 대안으로는 처음 만들 때처럼 질문을 읽은 뒤 한 번만 듣는 방식이 있었다.
- 실제로는 인식이 몇 초 만에 말 없이 끝나거나, 다른 읽기가 끼어들어 "다 읽으면 듣기" 설정을 지워서, 사용자의 "승인해" 가 어디에도 닿지 않고 120초 뒤 거부됐다. 읽는 동안 듣지 않는 것은 질문 자체("허용, 항상, 거부")를 답으로 알아듣기 때문이다.

#### 영어 합성은 조각으로 받아 시계로 잇는다

- Web HUD 는 소리를 0.32초 조각으로 받아 첫 조각부터 읽는다. 조각은 앞 조각이 끝나는 시각(Web Audio 시계)에 예약해 잇는다.
- 대안으로는 문장을 통째로 합성하는 방식과, 조각이 끝나는 때(`onended`)에 다음 조각을 시작하는 방식이 있었다.
- 통째로 합성하면 답이 길수록 첫 소리가 늦고, `onended` 에 다음을 시작하면 경계마다 틈이 생긴다. 근거는 [첫 소리까지](#main-답의-첫-소리까지-한-번에-문장마다-조각마다) 실험이다.

#### Qwen 합성 서버는 Docker 밖의 Mac 에 둔다

- Ollama 와 같은 구조로 Qwen 합성 서버를 Mac 에서 따로 띄우고, 백엔드가 그 서버를 부른다.
- 대안으로는 합성 모델을 다른 서비스처럼 Docker 안에서 돌리는 방식이 있었다.
- Docker 는 Mac 위의 리눅스 VM 이라 Apple GPU 를 못 쓴다. Docker 안에서는 두 단어에 3분이 걸렸다([합성 속도](#qwen3-tts-합성-속도-mac-gpu-와-docker-cpu)). 대신 Apple silicon Mac 에서만 된다.

#### 되묻는 말도 직전 목소리로

- `speak_english` 가 켜진 main 은 whisper 가 잘 못 들었을 때 영어 TTS 로 되묻는다(`voice.english_unclear`).
- 대안으로는 다른 에이전트처럼 한국어 TTS 로 되묻는 방식이 있었다.
- 직전 발화가 영어 목소리였는데 되묻는 말만 다른 목소리로 나오지 않게 하려는 것이다.

## 세부 동작

### 한 눈에 보기

<figure className="paper-fig">
  <FigureVoice />
  <figcaption><b>Figure 1.</b> (a) STT 와 TTS 는 브라우저가 기본이고 서버(faster-whisper, supertonic)로 바꿀 수 있다. 읽기 전에 서버가 마크다운 기호를 지우고 금액 숫자를 한글로 바꾼다. 영어 문장은 Piper 나 qwen 합성 서버로 따로 읽게 할 수 있고, `speak_english` 를 켜면 main 이 내는 한국어 글을 소리로만 영어로 옮겨 문장마다 읽는다. (b) 말로 시작한 대화는 듣기, 처리, 생각, 말하기를 돈다. (c) 음성 승인 답은 번호 순서로 해석하고, 애매하면 거부한다.</figcaption>
</figure>

Web HUD 의 기본 상태는 아래와 같다. 말로 시작한 뒤의 상태 기계는 [말로 이어 가는 대화](#말로-이어-가는-대화) 에 있다.

```mermaid
stateDiagram-v2
  [*] --> idle
  idle --> listening: 구체 클릭, 웨이크워드, 전역 단축키
  listening --> processing: 전사
  processing --> idle: user_message 전송 (대화가 열린다)
  idle --> speaking: 스케줄 알림, speak 표시된 🔔
  speaking --> idle
```

1. 기다리는 동안 웨이크워드, 구체 클릭, 데스크톱 전역 단축키로 듣기를 연다
2. 브라우저(Web Speech API)나 서버(whisper)가 받아 적는다. 서버 인식은 잘 못 들었으면 되묻고 멈춘다
3. 받아 적은 말을 `user_message` 로 보낸다. 승인 창이 열려 있으면 대화가 아니라 승인 답으로 쓴다
4. 응답이 오면 `voice_tts_request` 로 읽기를 요청한다. 서버가 기호를 지우고, `speak_english` 면 영어로 옮긴다
5. 서버 TTS 가 소리를 `voice_tts_audio` 로 돌려준다. `data` 가 비어 오면 브라우저가 직접 읽는다

### Web HUD

- 기다리는 동안 웨이크워드를 부르면 녹음한 문구(`wake_up`, 있으면)를 읽고 바로 듣는다([웨이크워드](#웨이크워드))
- 구체를 클릭하면 듣기를 시작하고, 듣는 중에 다시 누르면 취소한다. 읽는 중에 클릭하면 읽기만 멈춘다. 말로 시작한 요청은 응답을 읽어 주고, 대화 중에는 먼저 건네는 말도 읽는다. 스케줄 알림은 늘 읽고, 놓친 알림은 읽지 않는다
- 서버 TTS 는 `voice_tts_request` 로 요청하고 `voice_tts_audio` 로 받는다. `data` 가 비어 오면 브라우저가 직접 읽는다
- 읽기 전에 서버가 마크다운 기호를 지운다. `**`, `#`, 목록 기호, 표의 `|` 는 읽지 않고, 코드 블록과 URL 은 건너뛰고, 링크는 글자만 읽는다. 원, 만, 억 앞의 금액 숫자는 한글로 바꿔 `70,000,000원` 을 "칠천만원" 으로 읽는다(단위 없는 숫자는 그대로)
- 읽는 중에 `Esc` 를 누르거나 구체를 클릭하면 멈춘다. 합성을 기다리는 중이어도 멈추고, 늦게 도착한 오디오는 버린다. 멈추면 대화도 끝나 다시 듣지 않는다
- `포커스 모드 <작업>`, `포커스 종료` 는 `/focus` 명령으로 보낸다. 인식이 키워드를 틀리거나 앞을 잘라도 받는 규칙은 [Focus Mode](../mode/focus-mode.md#켜고-끄기) 에 있다

:::note

서버가 `voice_tts_request` 에 응답하지 않으면 화면이 "음성 처리 중" 에 멈춘다. 그래서 서버는 빈 응답이라도 돌려준다.

:::

#### 말로 이어 가는 대화

음성에는 모드 전환이 없다. 타이핑한 요청은 화면으로만 답한다. 구체 클릭, 웨이크워드, 데스크톱 전역 단축키처럼 말로 시작한 요청은 대화를 연다. 대화 중에는 응답을 읽어 준 뒤 다시 듣고, 먼저 건네는 말(🔔)도 읽은 뒤 답을 듣는다. 대화 중이 아니면 🔔 는 서버가 `speak` 로 표시한 것만 읽는다.

대화는 세 경우에 끝난다. 들었는데 말이 없을 때(서버 녹음은 약 8초 동안 말소리가 없을 때, 브라우저 인식은 말 없이 끝났을 때), 입력창에 적어 보냈을 때, 읽는 중에 `Esc` 나 구체 클릭으로 멈췄을 때다. 듣기 사이에 마이크를 잡아 두지 않으므로 블루투스 헤드셋은 실제로 듣는 동안에만 통화 음질로 바뀐다.

```mermaid
stateDiagram-v2
  [*] --> listening: 구체 클릭, 웨이크워드, 전역 단축키
  listening --> processing: 전사
  listening --> [*]: 말 없음
  processing --> thinking: user_message
  thinking --> speaking: 응답 끝
  thinking --> speaking: 승인 요청 (명령 X 를 실행할까요)
  thinking --> [*]: 입력창으로 보냄
  speaking --> listening: 응답, 승인 질문, 🔔 를 다 읽음
  speaking --> thinking: 승인 되읽기 뒤 (작업 계속)
  speaking --> [*]: Esc 또는 구체 클릭
```

대화 중이거나 말로 시작한 요청에서 승인이 필요하면 되묻고 듣는다. 음성으로 묻는 동안은 화면을 가리는 모달 대신 아래쪽에 작은 띠로 명령과 버튼을 보여 준다. 승인 창이 열려 있을 때 들은 말은 대화로 보내지 않고 승인 답으로 쓴다. 브라우저 인식은 몇 초 말이 없으면 끝나기 때문에, 답을 들을 때까지 다시 듣는다(최대 20번). 승인을 기다리는 동안에는 말 없이 끝난 듣기가 대화를 끝내지 않는다. 읽는 동안에는 듣지 않는다.

음성으로 받은 승인 답은 애매하면 거부 쪽으로 해석한다. 부정어가 있으면 거부하고, 분명한 긍정이면 허용한다. 그 밖의 말("그거 돌려")은 사고 모델에 물어 `allow`/`always` 일 때만 허용하고 나머지는 거부한다. gemma4:e2b 로 실측했을 때 승인 답 11문장 중 허용하면 안 되는 말을 허용한 경우는 0건이었다. 분류기 실험은 [Tools and Approval](./tools-and-approval.md) 에 있다.

```mermaid
flowchart TD
  A[전사 한 줄] --> D{부정어가 있나<br/>거부, 아니, 하지 마, 취소}
  D -- 예 --> N[거부]
  D -- 아니오 --> AL{항상 키워드<br/>패턴 제안이 있을 때}
  AL -- 예 --> ALW[항상 허용]
  AL -- 아니오 --> Y{허용 키워드나<br/>네, 응 단독}
  Y -- 예 --> OK[허용]
  Y -- 아니오 --> C[reply_classify approval]
  C -->|allow| OK
  C -->|always| ALW
  C -->|deny, unclear,<br/>시간 초과, 사고 꺼짐| N
  N --> R[되읽기: 거부로 들었습니다]
  OK --> R2[되읽기: 허용으로 들었습니다]
  ALW --> R3[되읽기: 항상 허용으로 들었습니다]
```

### 잘 못 알아들으면 다시 묻는다

whisper 로 인식할 때 결과가 비었거나, 말소리가 없다는 확률(`no_speech_prob`)이 0.6 을 넘거나, 평균 로그 확률이 -1.0 보다 낮으면 잘 못 들은 것으로 본다. 이때는 받아 적은 말을 에이전트에 넘기지 않고 `voice_stt_result` 에 `unclear: true` 를 실어 보낸 뒤 되묻는 말을 읽는다.

| 에이전트 | 되묻는 말 | 목소리 |
|---|---|---|
| main | I'm sorry, I didn't catch that.(`voice.english_unclear` 로 바꾼다) | 영어 TTS |
| 그 밖 | 잘 못 들었어요. 한 번 더 말씀해 주세요. | 한국어 TTS |

판정 값은 `voice/voice_service.py` 의 `NO_SPEECH_MAX`, `AVG_LOGPROB_MIN` 이다. 백엔드 로그의 `[Voice] stt` 줄에 두 값과 판정이 남는다.

### 브라우저 인식이 없을 때

`ASH_VOICE__STT_PROVIDER=browser` 인데 브라우저에 Web Speech API 가 없거나 인식이 실패하면, `ASH_VOICE__STT_FALLBACK`(기본 `whisper`)에 따라 HUD 가 직접 녹음하고 서버가 whisper 로 받아 적는다. 데스크톱 앱(Electron)은 Web Speech API 가 `network` 오류로 실패하므로 늘 이 길로 간다. whisper 모델은 처음 쓸 때 읽고, `voice` extra 가 있어야 한다.

### 화면 밖으로

화면이 소리 내어 읽은 말은 `spoken` 알림으로 Slack, Discord, Web Push 에도 간다(`ASH_NOTIFY__KINDS` 에 `spoken` 이 있을 때). 화면이 한 답을 문장 조각으로 나눠 읽으면 첫 조각에서 원문 전체로 한 번만 보낸다. 녹음 문구는 화면이 재생한 뒤 `voice_spoken` 으로 알려 오면 그 문장으로 보낸다. 🔔, 뒤로 넘긴 작업의 답, 스케줄 알림은 서버가 이미 따로 보내므로 읽어도 다시 보내지 않는다.

디스코드 봇 토큰, 서버 id, 사용자 id(`ASH_NOTIFY__DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`, `DISCORD_USER_ID`)가 모두 있으면, 사용자가 음성 채널에 있을 때 봇이 그 채널에 들어가 알림을 읽고 나간다(`core/notify/discord_voice.py`). 읽는 종류는 `ASH_NOTIFY__DISCORD_VOICE_KINDS`(기본 `reminder`, `proactive`)다. `spoken` 은 화면이 이미 읽은 말이라 글로만 보낸다.

- 보낸 에이전트 이름, 제목, 본문 순으로 읽는다. 본문은 화면과 같은 `speech_text` 로 기호를 지운다
- 300자를 넘으면 앞부분만 읽고 "나머지는 디스코드 글로 남겼어요." 를 붙인 뒤 전문을 글로도 보낸다
- 한국어는 `ASH_NOTIFY__DISCORD_TTS_PROVIDER`(기본 `supertonic`)가, 영어 문장은 `ENGLISH_TTS_PROVIDER` 가 읽는다. `speak_english` 의 영어 옮기기는 하지 않는다
- 사용자가 음성 채널에 없거나, 합성이나 재생이 실패하면 webhook 글로 보낸다. 알림은 한 번에 하나씩 읽는다
- `uv sync --extra discord` 와 ffmpeg 가 필요하다. Docker 의 web 이미지에는 둘 다 들어 있다. discord.py 가 없으면 로그에 경고를 남기고 글로만 보낸다

### STT 와 TTS 프로바이더

음성 인식(STT)과 음성 합성(TTS)을 브라우저에서 할지 서버에서 할지는 설정으로 정한다.

| | `browser`(기본) | 서버 |
|---|---|---|
| STT | Web Speech API 가 브라우저에서 인식 | `whisper`: 브라우저가 MediaRecorder 로 녹음해 `voice_stt_submit` 으로 보내고 faster-whisper 가 전사 |
| TTS | Web Speech API 가 합성 | `supertonic`: ONNX 합성 결과를 WAV 로 돌려준다 |
| 영어 TTS | `TTS` 와 같은 프로바이더 | `piper`: Piper 음성 모델 하나로 영어 문장만 합성한다. `qwen`: Mac 호스트의 Qwen3-TTS 합성 서버에 맡긴다 |

whisper 와 supertonic 은 `uv sync --extra voice`, piper 는 `--extra piper` 로 설치한다. Docker 의 web 이미지에는 둘 다 들어 있다.

`ASH_VOICE__WHISPER_MODEL_SIZE`(기본 `base`)는 whisper 모델 크기로, `SUPERTONIC_MODEL`(기본 `supertonic-3`)은 supertonic 모델 이름으로 넘어간다. whisper 언어는 한국어로 고정돼 있다. `STT_LANG` 은 접속 때 화면에 보내지만 브라우저 인식은 이 값을 읽지 않고 `ko-KR` 로 듣는다.

### 영어 문장은 Piper 음성으로

`ASH_VOICE__ENGLISH_TTS_PROVIDER=piper` 를 두면 영어로만 된 문장은 Piper 음성 모델이 읽고, 나머지는 `TTS_PROVIDER` 가 읽는다. 한글, 가나, 한자가 한 글자라도 섞이면 영어로 보지 않는다. Piper 모델이 영어 전용이라 한국어 문장을 넣으면 발음이 무너지기 때문이다.

```bash
ASH_VOICE__ENGLISH_TTS_PROVIDER=piper
ASH_VOICE__PIPER_MODEL=~/.ash/voices/en-voice.onnx
```

Piper 음성 모델(`.onnx`, `.onnx.json`)을 받아 `~/.ash/voices/` 에 같은 이름으로 나란히 둔다. 모델은 레포에 넣지 않는다.

Docker 에서는 `~/.ash` 가 `ash_data` 볼륨이다. 호스트에 받은 파일을 `docker compose cp` 로 넣고 백엔드를 다시 띄운다.

```bash
docker compose exec ash-backend mkdir -p /root/.ash/voices
docker compose cp en-voice.onnx ash-backend:/root/.ash/voices/
docker compose cp en-voice.onnx.json ash-backend:/root/.ash/voices/
docker compose restart ash-backend
```

:::warning

실존 인물의 목소리를 흉내 낸 모델은 쓰기 전에 그 모델의 라이선스와 용도 제한을 확인한다.

:::

모델 파일이 없거나 piper 가 설치되지 않았으면 서버 음성이 통째로 꺼지고 브라우저가 모두 읽는다. 백엔드 로그에 `[Voice] 서버 음성 비활성화` 가 남는다.

### Qwen3-TTS 합성 서버

`ASH_VOICE__ENGLISH_TTS_PROVIDER=qwen` 이면 영어 문장을 Qwen3-TTS 1.7B 가 기준 녹음 한 클립(`reference.wav`, 4~12초)의 목소리로 합성한다. 기준 녹음은 쓸 권리가 있는 목소리만 둔다.

모델은 MLX 로 Apple GPU(Metal)에서 돈다. 합성 서버(`services/qwen_tts`)를 Mac 에서 따로 띄우고 백엔드가 `host.docker.internal:8770` 으로 부른다. 서버에 닿지 않거나 실패하면 `PIPER_MODEL` 로 읽어 소리가 끊기지 않는다(로그 `[Voice] qwen 합성 서버에 닿지 않아 Piper 로 읽는다`).

```bash
services/qwen_tts/setup.sh            # 잠긴 버전(mlx-audio 0.6.2, mlx 0.32.4)으로 환경을 맞춘다. 다시 실행해도 같다
mkdir -p ~/.ash/voices/qwen        # voice.json(모델, 버전, 기준 녹음 대본)과 reference.wav 를 둔다
services/qwen_tts/run.sh              # 127.0.0.1:8770. GET /health, POST /tts {"text"} -> WAV(24kHz), POST /tts/stream -> 조각
services/qwen_tts/install-launchd.sh  # ~/.ash/qwen-tts 로 복사해 로그인할 때 띄우고 죽으면 다시 띄운다(로그 ~/.ash/logs/qwen-tts.log)
```

- 모델(bf16 4.2GB)은 서버가 뜰 때 한 번 읽고 첫 문장으로 데운다. 메모리를 그만큼 계속 쓴다
- `/tts/stream` 은 조각마다 4바이트 길이(LE)와 PCM s16le 를 보내고 길이 0 으로 끝을 알린다. 끝 표시 없이 닫히면 백엔드는 중간에 끊긴 것으로 보고 그 문장의 나머지는 읽지 않는다(로그 `[Voice] qwen 조각 합성이 중간에 끊겨`). 이미 읽은 소리 뒤에 같은 문장을 Piper 로 처음부터 다시 읽으면 더 어색하다. 첫 조각 전에 닿지 않으면 그 문장을 Piper 로 통째로 읽는다
- 요청은 한 번에 하나씩 합성한다(MLX 모델은 동시에 두 번 생성하지 못한다). 매 요청 같은 seed 라 같은 문장은 같은 소리다
- 서버는 127.0.0.1 에만 연다. Docker Desktop 의 `host.docker.internal` 은 호스트의 루프백에 닿는다
- 기준 녹음은 손대지 않는다. 잡음 제거를 걸면 오히려 나빠졌다(UTMOS 4.07 에서 3.90)
- launchd 로 띄운 프로그램은 macOS 개인정보 보호 때문에 Desktop, Documents 아래 파일을 열지 못한다(`Operation not permitted`, 종료 코드 126). 그래서 등록 스크립트는 서버를 `~/.ash/qwen-tts` 로 복사해 그 자리에서 띄운다. 서버를 고치면 등록 스크립트를 다시 실행한다

### main 이 하는 말을 영어 목소리로

main 의 답은 한국어라 그대로 두면 한국어 TTS(supertonic)가 읽는다. `ASH_VOICE__SPEAK_ENGLISH=true` 를 두면 main 이 소리 내는 한국어 글(답, 🔔, filler, 앞으로 생길 종류 모두)을 소리로만 짧은 영어 구어체로 옮겨 영어 TTS(`piper` 또는 `qwen`)로 읽는다. 화면에 쓰는 글은 한국어 그대로다.

- 옮기기는 메인 모델에 한 번 묻는다. 두 문장, 45단어 안으로 줄이고 이름, 숫자, 날짜는 그대로 둔다. 말투는 `voice.english_style`(기본 "a calm, polite assistant")로 정한다
- Web HUD 는 소리를 나오는 대로 0.32초 조각으로 받아(`stream`) 첫 조각부터 읽는다
- 8초 안에 못 옮기거나 영어가 아닌 답이 오면 한국어 원문을 다른 목소리로 읽지 않고 `voice.english_fallback`(기본 "I've put it on your screen.")을 읽는다
- 팀 에이전트의 말은 옮기지 않고 원문 그대로 읽는다
- 영어 TTS(`ENGLISH_TTS_PROVIDER`)가 없으면 켜도 아무 일도 하지 않는다

### 음성 모델 폴더

직접 학습하거나 받은 음성 모델은 레포의 `models/` 폴더에 두고 쓴다. 이 폴더는 `.gitignore` 에 있어 GitHub 에 올라가지 않는다. 음성 모델은 비상업 라이선스인 경우가 많기 때문이다.

| 모델 | 파일 | 하는 일 |
|---|---|---|
| TTS | `models/tts/voice.onnx`, `voice.onnx.json` | 영어 문장을 읽는다. Piper 음성이라 위의 `PIPER_MODEL` 로 지정한다. `qwen` 을 쓰면 서버에 닿지 않을 때만 읽는다 |
| 읽기 문구 | `models/tts/phrases/phrases.json`, wav | 정해진 순간에 합성 대신 녹음한 문구를 읽는다 |
| 웨이크워드 | `models/wakeword/<wake_model_file>`(기본 `wake.onnx`), `melspectrogram.onnx`, `embedding_model.onnx` | 기다리는 동안 웨이크워드를 들으면 듣기를 연다 |

Docker 는 `./models` 를 `/app/models` 로 읽기 전용 마운트한다. `.env` 에 경로를 두고 백엔드를 다시 띄운다. 웨이크워드는 `wake` extra 가 필요하고 web 이미지에 들어 있다.

```bash
ASH_VOICE__ENGLISH_TTS_PROVIDER=piper
ASH_VOICE__PIPER_MODEL=/app/models/tts/voice.onnx
ASH_VOICE__PHRASES_DIR=/app/models/tts/phrases
ASH_VOICE__WAKE_MODEL_DIR=/app/models/wakeword
ASH_VOICE__WAKE_THRESHOLD=0.5
```

웨이크워드 파일 이름, whisper 가 잘못 적기 쉬운 이름, 영어로 옮길 때의 말투와 고정 문장처럼 에이전트 이름에 묶인 값은 저장소에 두지 않고 `~/.ash/settings.yaml` 에 둔다.

```yaml
# ~/.ash/settings.yaml
voice:
  wake_model_file: max.onnx          # models/wakeword/ 안의 파일 이름
  whisper_hotwords: "Max"            # whisper 가 비슷한 소리로 잘못 적는 이름
  english_style: "a calm, polite assistant"
  english_fallback: "I've put it on your screen."
  english_unclear: "I'm sorry, I didn't catch that."
```

경로를 비우거나 파일이 없으면 그 기능만 꺼진다. 웨이크워드가 꺼지면 백엔드 로그에 `[Voice] 웨이크워드 비활성화` 와 빠진 파일이 남는다.

#### 읽기 문구

말로 이어 가는 대화 중이거나 음성으로 시작한 요청에서만 읽는다. 웨이크워드를 들었을 때의 문구는 늘 읽는다. `phrases.json` 은 문구 이름마다 `audio`(wav 파일)와 `text`(읽는 문장)를 가진다. 목록에 없거나 wav 가 없는 문구는 조용히 건너뛴다.

| 순간 | 문구 이름 |
|---|---|
| 웨이크워드를 들음 | `wake_up` |
| `web_search` 도구 시작 | `web_search` |
| `remember_task_pattern` 도구 시작 | `remember_pattern` |
| 💬 filler(오래 걸리는 요청을 뒤로 넘김). filler 문장은 화면에만 쓰고 읽지 않는다 | `horizontal_task` |
| `/focus` 로 Focus 를 켜고 끔 | `focus_mode_enter`, `focus_mode_quit` |
| Focus 분석 갱신 시작 | `analysis` |
| 구체 옆 화살표나 밀기로 에이전트 전환 | `persona_main`, `persona_<에이전트 id>` |

접속할 때 서버가 되살리는 Focus 는 문구를 읽지 않는다. 사용자가 보낸 `/focus` 로 바뀐 경우만 읽는다. wav 는 `GET /api/voice/phrases/{name}` 으로 처음 읽을 때 한 번 받는다.

#### 웨이크워드

기다리는 동안 브라우저가 마이크 소리를 16kHz PCM 으로 WebSocket 바이너리 프레임에 실어 보낸다. 서버는 연결마다 openWakeWord 감지기를 하나 두고 80ms 마다 점수를 매긴다. 점수가 임계치를 넘으면 `voice_wake` 를 보내고, 화면은 `wake_up` 문구(있으면)를 읽은 뒤 바로 듣는다. 사용자의 말을 듣는 중과 승인 중에는 보내지 않는다. 읽거나 답하는 중에 부르면 읽던 것을 끊고 듣는다. 깨워 보낸 요청은 말로 시작한 요청이라 대화가 열리고, 응답을 다 읽은 뒤 다시 듣는다.

이름 끝 무렵 여러 프레임이 연달아 임계치를 넘으므로, 첫 프레임에서 한 번 깨고 그 뒤 1초는 무시한다.

소리만으로는 비슷한 말에 깨어날 수 있다. 이름의 표기를 적어 두면 감지한 뒤 앞뒤 2초를 서버 STT 로 받아 적어, 글에 이름이 있을 때만 깬다. 확인에 1초쯤 걸린다. 서버 STT 가 없거나 늦으면 `voice.wake_threshold` 를 넘는 점수에서만 깬다.

```yaml
# ~/.ash/settings.yaml
voice:
  wake_names: 애쉬,ash
  wake_candidate_threshold: 0.2   # 글로 확인할 후보로 볼 점수
```

#### 나에게 한 말만 듣기

답을 읽은 뒤에는 이름을 부르지 않아도 이어 듣는다. 그때 들린 말이 에이전트에게 한 말이 아니면 답하지 않고 다시 듣는다. 이름을 부르거나 듣기를 눌러서 한 말은 가리지 않는다.

- **목소리**: 설정 화면의 "내 목소리" 에서 문장 다섯 개를 읽어 등록하면, 다른 사람의 말을 거른다. 소리는 저장하지 않고 특징 숫자만 서버에 남는다. [WeSpeaker ResNet34-LM](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM)(CC BY 4.0)의 `voxceleb_resnet34_LM.onnx` 를 받아 경로를 적는다.
- **내용**: 로컬 Ollama 모델이 직전 답과 견주어, 옆 사람에게 한 말이나 혼잣말을 거른다. 모델이 2초 안에 답하지 못하면 에이전트에게 한 말로 본다.

```yaml
# ~/.ash/settings.yaml
voice:
  addressee_model: gemma4:e2b-it-qat
  addressee_base_url: http://host.docker.internal:11434
  speaker_model: /app/models/speaker/voxceleb_resnet34_LM.onnx
```

짧은 요청을 남에게 한 말로 잘못 볼 때가 있다. 이름을 붙여 다시 말하면 받는다. 브라우저 인식을 쓰면 이 기능은 동작하지 않는다. 설정 화면의 "나에게 한 말만 듣기" 로 끈다.

#### 곁에서 듣기 (시험 운전)

부르지 않아도 생활 대화를 듣다가, 도움이 필요한 순간을 찾는 기능의 시험 운전이다. 처음에는 소리 내어 말하지 않는다. "이때 이렇게 말하려 했다" 를 HUD 카드에만 남기고, 맞음과 틀림을 눌러 모은다. 기본은 꺼져 있고, 켜져 있는 동안에는 카드가 늘 보인다.

- 견주는 것은 열린 약속과 앞으로 30일의 캘린더 일정이다. 대화가 여기에 어긋나거나, 기한을 넘기려 하거나, 여기서 답을 찾을 수 있을 때만 말하려 한다.
- 들은 말은 최근 3분만 메모리에 있다가 버린다. 저장하지도 로그에 남기지도 않고, 판단은 로컬 Ollama 모델이 한다. 소리 내어 말할 때 `speak_english` 가 켜져 있으면 말할 문장만 번역하러 외부 모델로 나간다.
- 이름을 부르거나 "조용히 해" 라고 하면 바로 멈춘다.
- 최근 표시 20개 중 18개 이상이 맞음이고 "곁에서 듣다가 먼저 말하기" 를 켰을 때만 소리 내어 말한다. 하루 3번까지이고, 틀림이 쌓이면 다시 잠긴다.
- 틀림이 셋 이상 모이면 말하지 않을 종류를 카드에 제안한다. 과거 표시로 검사해 맞음을 막지 않는 것만 보이고, 적용을 눌러야 쓴다. 언제든 되돌린다.

```yaml
# ~/.ash/settings.yaml
voice:
  overhear_model: gemma4:e4b   # addressee_base_url 의 Ollama 를 쓴다
  overhear_enabled: true       # 설정 화면의 "곁에서 듣기 시험 운전" 과 같다
  overhear_speak: false        # 켜도 표시가 쌓여 풀릴 때까지는 잠겨 있다
```

`gemma4:e4b` 는 메모리를 9GB 쓰고, 말해야 할 때의 절반 남짓을 놓친다. 곁에 다른 사람이 있으면 듣고 있다고 먼저 알린다.

#### 조용히 있게 하기

"조용히 해", "그만", "shut up" 이라고 말하거나 적으면 에이전트에 넘기지 않고 바로 멈춘다. 대답도 하지 않는다. 상태 라벨이 `QUIET` 로 바뀌고, 이름을 부르거나 듣기를 직접 켤 때까지 스스로 듣지도, 읽지도, 먼저 말을 걸지도 않는다. 하던 작업은 이어 하고 답은 화면에만 보인다. 재시작해도 이어진다.

읽는 중에는 이름을 부르지 않고 말해도 된다. 그동안만 말소리를 받아 적어 멈추라는 말인지 보고, 아니면 버린다. 이 기능은 웨이크워드가 켜져 있고 서버 STT 를 쓸 수 있을 때 동작한다. "음악 그만 틀어" 처럼 다른 일을 가리키는 말은 그대로 에이전트에 간다.

:::note

openwakeword 는 리눅스에서 `tflite-runtime` 을 요구하지만 arm64 휠이 없어 Apple Silicon 의 Docker 에서 설치가 깨진다. onnx 로만 돌리므로 `pyproject.toml` 의 `override-dependencies` 로 뺐다.

:::

:::warning

음성 모델은 받은 곳의 라이선스를 따른다. 실존 인물이나 작품 속 인물의 목소리를 흉내 낸 모델은 비상업 용도로만 쓰고 git 에 올리지 않는다. 웨이크워드의 특징 모델(openWakeWord)도 CC BY-NC-SA 4.0 이다.

:::

### 한계

- Qwen 합성 서버는 Apple silicon Mac 에서만 된다. 리눅스 서버로 옮기면 이 방식은 쓸 수 없다
- 재시작 직후 첫 번역은 모델 연결을 여느라 8초를 넘길 수 있다. 그때는 `voice.english_fallback` 문장이 나온다
- 웨이크워드가 켜져 있으면 기다리는 동안에도 마이크가 계속 열려 있어 브라우저의 녹음 표시가 꺼지지 않는다. 닫으려면 `ASH_VOICE__WAKE_MODEL_DIR` 를 비운다
- 웨이크워드는 모델을 학습한 이름과 발음만 알아듣는다. 합성 음성으로만 학습한 모델은 비슷한 소리에 깨어날 수 있다
- 브라우저 STT 는 Chrome 계열에서 동작한다. 지원하지 않는 브라우저에서는 SYS 에러가 한 줄 뜬다
- 음성으로 Focus 를 켜는 말은 인식이 키워드를 잘라 버리면 되살리지 못한다([Focus 키워드 해석](#실제-전사-기록에서-focus-키워드-해석))

### 구현 위치

- 구현: `services/qwen_tts/`(Mac 의 Qwen3-TTS 합성 서버와 launchd 등록), `ui/web/ws_tasks.py` 의 `run_tts`(옮기기, 문장 나누기, 조각 중계), `voice/`(서버 프로바이더, `voice_service.py` 의 영어 판정, `english.py` 의 영어로 옮기기, `speech_text.py` 의 기호 지우기, `wake.py` 의 웨이크워드 감지, `ear_service.py` 의 이름 확인과 멈추라는 말 듣기, `hush.py` 의 판정과 상태, `phrases.py` 의 읽기 문구), `ui/web/router/voice_router.py`(문구 wav), `ui/web/static/voice.js`(브라우저 상태 기계, 조각 예약 재생), `app/wake.js` 와 `wake-worklet.js`(마이크 캡처), `app/phrases.js`(문구 받기)

왼쪽이 사용자와 화면, 가운데가 코드 모듈, 오른쪽이 저장소다. 화살표는 호출이나 데이터의 방향이다.

```mermaid
flowchart LR
  EVT[app/events.js<br/>응답, 🔔, 승인] --> VUI[app/voice-ui.js<br/>말로 이어 가는 대화]
  VUI --> VM[VoiceManager<br/>voice.js]
  VM --> SR[Web Speech 인식<br/>또는 MediaRecorder]
  VM --> TTS[speechSynthesis<br/>또는 voice_tts_audio]
  SR -->|server STT| STT[voice/ whisper]
  TTS -->|server TTS| SPT[voice/speech_text.py<br/>기호 지우기, 금액은 한글]
  SPT --> ENG[voice/english.py<br/>speak_english 면 영어로 옮김]
  ENG --> SUP[voice/ supertonic<br/>영어는 piper 또는 qwen]
  SUP -->|qwen| QS[services/qwen_tts<br/>Mac GPU 합성 서버]
  VUI --> APR[app/approval.js<br/>음성 승인 답]
  VUI --> PHR[app/phrases.js<br/>읽기 문구] --> PAPI["GET /api/voice/phrases/{name}"]
  WAKE[app/wake.js<br/>wake-worklet.js] -->|PCM 바이너리 프레임| WD[voice/wake.py<br/>openWakeWord]
  WD -->|voice_wake| VUI
  PAPI --> MD[(models/)]
  WD --> MD
  APR --> RPL[app/reply.js<br/>reply_classify]
```

- 핵심 모듈: `ui/web/static/voice.js`, `voice/`
- 저장: 없음. 모델은 `models/`(git 밖)에서 읽기만 한다

## Performance Experiments

음성 합성 속도, 첫 소리까지 걸리는 시간, 음성 명령의 키워드 해석을 차례로 쟀다.

### Piper 영어 음성 합성 속도

- **질문**: CPU 만으로 Piper 영어 합성이 대화에 쓸 만큼 빠른가
- **설정**: 백엔드 컨테이너(aarch64, 14코어, CPU 만)에서 지금 쓰는 Piper 모델(63MB, 22.05kHz, `noise_scale` 0.4)로 길이가 다른 영어 문장 넷을 합성했다
- **결과**:

<figure className="paper-fig">
  <FigureExpVoice />
  <figcaption><b>Figure 2.</b> 합성 시간은 음성 길이의 0.03~0.04배다. 110자 문장(5.8초 분량)도 0.2초 안에 합성된다.</figcaption>
</figure>

- **해석**: 문장 하나를 통째로 합성한 뒤 보내므로, 듣기 시작까지는 합성 시간만큼 기다린다. 긴 문장도 0.2초 안쪽이다. 앞서 high 품질 모델로 잰 값은 음성 길이의 0.19~0.22배(110자에 1.3초)였다. `qwen` 을 쓸 때 서버에 닿지 않으면 이 Piper 음성이 대신 읽는다
- **한계**: 문장 넷, CPU 한 환경의 측정이다. 소리 품질은 재지 않았다
- **재현**: `scripts/experiments/piper_speed.py` 를 컨테이너에서 실행한다

### Qwen3-TTS 합성 속도: Mac GPU 와 Docker CPU

- **질문**: Qwen3-TTS 를 Docker 안에서 돌릴 수 있나, 아니면 Mac GPU 가 필요한가
- **설정**: 같은 모델(1.7B bf16), 같은 기준 녹음, 같은 seed 로 영어 문장 다섯을 합성했다(첫 호출은 빼고 잰다). M4 Pro, Docker 는 14코어 23GB
- **결과**:

| 문장(소리 길이) | Mac GPU | Docker CPU |
|---|---|---|
| 모델 로드 | 3.0초 | 18.8초 |
| Yes? (0.6초) | 0.48초 | 185.7초 |
| I've put it on your screen. (2.3초) | 1.22초 | 재지 않음 |
| Your meeting with the team starts in ten minutes. (3.4초) | 1.69초 | 재지 않음 |
| 16단어 문장(5.7초) | 2.65초 | 재지 않음 |

- **해석**: Mac GPU 는 합성 시간이 소리 길이의 0.5배 안팎이라 대화에 쓸 수 있다. 지금 Piper 모델(0.03배)보다는 느리다. Docker 안에서는 mlx 의 CPU 빌드가 설치되고 돌지만 두 단어에 3분이 걸렸고, 14코어 중 하나만 썼다. 그래서 합성 서버를 Docker 밖에 두었다
- **한계**: Docker CPU 는 가장 짧은 문장 하나만 쟀다. 문장 다섯, 한 기기의 측정이다
- **재현**: `services/qwen_tts/bench.py <voice 디렉터리> <출력 디렉터리>`

### main 답의 첫 소리까지: 한 번에, 문장마다, 조각마다

- **질문**: `speak_english` 에서 영어로 옮긴 답을 언제부터 들을 수 있나, 합성 단위를 바꾸면 얼마나 줄어드나
- **설정**: main 의 한국어 답 세 개(짧은 확인, 회의와 날씨, 목록 세 건)를 Web HUD 와 같은 `voice_tts_request` 로 읽혔다. 요청을 보내고 소리가 처음 올 때까지 잰다. 번역은 gpt-4o-mini, 합성은 Qwen3-TTS 1.7B(Mac GPU). 한 번에 합성, 문장마다 합성, 조각마다 받기(지금) 셋을 비교했다
- **결과**:

| 답 | 번역 | 한 번에 합성 | 문장마다 합성 | 조각마다(지금) |
|---|---|---|---|---|
| 짧은 확인(6단어) | 0.9~1.9초 | 2.6초 | 2.0초 | 1.2초 |
| 회의와 날씨(28단어) | 1.0~1.9초 | 5.0~5.9초 | 3.1~3.9초 | 1.8~2.2초 |
| 목록 세 건(33~40단어) | 1.3~1.8초 | 7.0~7.8초 | 3.0~3.3초 | 1.9~2.1초 |

- **해석**: 번역은 1~2초로 일정하고, 합성은 단어당 0.11초 안팎이라 한 번에 합성하면 길수록 늦다. 조각마다 받으면 첫 소리가 번역 끝에서 0.3초 뒤로, 답 길이와 상관없다. 재시작 직후 첫 번역은 2.8초까지 걸렸다. 지금 Web HUD 는 조각마다 받는다
- **이어 붙이기**: 조각은 소리 길이의 절반쯤 걸려 만들어진다(12.4초 소리를 5.7초에). 도착 시각으로 재생 시각표를 짜 보면 앞 조각이 끝나기 전에 다음 조각이 늘 와 있었다(빈틈 0ms, 문장이 바뀌는 곳 포함). 이어 붙인 경계의 표본 차이(최대 0.14)는 조각 안 표본 차이의 99.9 백분위(0.21~0.32)보다 작아 경계에서 튀는 소리는 없다
- **한계**: 경계 확인은 표본 값으로 본 것이고, 귀로 들어 본 확인은 아니다. 화면은 앞 조각이 끝난 뒤에 조각이 오면 콘솔에 `[voice] underrun` 을 남긴다
- **재현**: 백엔드 로그 `[Voice] tts translate=... first_chunk=...` 에 같은 값이 남는다

### 실제 전사 기록에서 Focus 키워드 해석

- **질문**: 음성으로 Focus 를 켜고 끄는 말이 인식 오류에도 명령으로 잡히나
- **설정**: Chrome 음성 인식(ko-KR)으로 Focus 를 켜고 끄려 한 실제 시도 다섯 번의 전사문을, 키워드 해석을 고치기 전과 후로 다시 돌렸다
- **결과**:

| 의도 | 실제 전사문 | 고치기 전 | 고친 뒤 |
|---|---|---|---|
| 시작 | 버스 모드 | 대화로 감 | `/focus`(현황 보기) |
| 시작 | 다음 주 회의 아젠다 만들어 줘 | 대화로 감 | 대화로 감 |
| 시작 | Please make the meeting timer for next week | 대화로 감 | 대화로 감 |
| 종료 | 동요 | 대화로 감 | `/focus stop` |
| 종료 | 종료 | 대화로 감 | `/focus stop` |

- **해석**: 종료는 두 번 모두 잡게 됐다. Focus 중일 때만 "종료" 한마디를 받으므로, Focus 가 아닐 때의 같은 말은 대화로 간다. 시작은 여전히 어렵다. 인식이 키워드를 통째로 잘라 버리면(두 번째) 문장에서 되살릴 정보가 없고, 영어로 인식된 경우(세 번째)도 마찬가지다. 그래서 키워드를 문장 끝에 두는 방법("…, 포커스 모드로")을 안내한다
- **한계**: 다섯 번은 작은 표본이다. 고친 규칙이 잘못 켜는 경우("버스 시간 알려줘", "종료 시간 알려줘")는 따로 단위 검사로 확인했다
- **재현**: 규칙은 `ui/web/static/app/focus.js` 에 있다
