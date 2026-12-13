# ash-industry 문서 사이트

Docusaurus. 문서는 `docs/` 아래 Markdown 이고 폴더 구조가 곧 목차다.

```bash
npm install
npm start        # http://localhost:3000/Ash-Industry/
npm run build    # build/ 에 정적 파일
```

## 디자인 토큰

색은 `src/css/custom.css` 의 `--ash-*` 토큰만 쓴다. 주황 primary 와 다크 기본은 HUD 브랜드이고, 위계 장치(반경, 모노 라벨, 1px 선, 면, 가지선 레일)는 제품 소개 사이트의 문법을 빌린 것이다.

| 토큰 | 역할 |
|---|---|
| `--ash-bg`, `--ash-surface`, `--ash-pale`, `--ash-deep` | 면 네 벌. 본문, 카드, 연한 면(콜아웃, 표 머리, 인라인 코드), 어두운 면(랜딩 히어로와 Web HUD 섹션) |
| `--ash-text`, `--ash-text-secondary`, `--ash-text-muted` | 글자 세 단. 다크는 알파 100, 62, 42% |
| `--ash-border` | 선 하나. 라이트 `#e5e7eb`, 다크 흰색 10%. `--ash-hairline` 은 같은 값의 옛 이름 |
| `--ash-radius-s`, `-m`, `-l` | 2, 4, 6px. 버튼과 뱃지, 카드와 콜아웃과 코드 블록, 그림과 세그먼트 |
| `--ash-line` | primary 에서 accent 로 가는 1px 그라데이션. 랜딩 라벨 아래, CTA 위, 카드 키워드 앞에만 |
| `--ash-font-serif` | Noto Serif KR 400. 랜딩 h1 과 문서 h1 에만 |

라벨 자리(navbar 제목, 사이드바 카테고리, 콜아웃 머리, 표 머리, 코드 블록 제목, 푸터 제목)는 `.kicker` 와 같은 모노 대문자 0.72rem, 자간 0.14em 이다. 사이드바와 목차는 1px 줄기에 9px 가지, 현재 항목만 primary 2px 가지다.

글꼴은 npm 패키지(`pretendard`, `@fontsource/noto-serif-kr`, `@fontsource-variable/jetbrains-mono`)를 `custom.css` 에서 import 해 자체 호스팅한다. 외부 CDN 을 부르지 않는다.

다이어그램은 mermaid 코드블록으로 쓴다. 레포의 `docs/api_spec.md`, `docs/view_spec.md` 가 정본 명세이고 이 사이트는 설명이다.

`package.json` 의 `overrides` 가 mermaid 를 11.x 최신(11.17.2, 보안 패치 포함)으로 고정한다. 테마가 끌어오는 12.x 에서는 한 페이지의 두 번째 flowchart 가 그려지지 않았다(2026년 10월, theme-mermaid 3.10.2). 테마가 올라가면 고정을 풀고 `concepts/conversation/tools-and-approval` 과 `concepts/conversation/scheduling` 에서 도식이 다 나오는지 본다.

나머지 `overrides` 는 보안 패치용이다. 모두 Docusaurus 가 끌어오는 간접 의존성이고, 상위 패키지가 아직 패치 버전을 요구하지 않아 직접 올렸다(2026년 10월, Dependabot 알림 기준).

| 패키지 | 끌어오는 곳 | 고정 | 확인한 것 |
|---|---|---|---|
| `katex` | mermaid | 0.18.11 | mermaid 는 `^0.16.47` 을 요구하지만 수식 도표를 쓰지 않는다 |
| `lodash-es` | mermaid 파서(langium, chevrotain) | 4.18.1 | |
| `postcss-selector-parser` | cssnano 6 | 7.1.6 | 6.x 에는 패치가 없다. 빌드 페이지 수가 같다 |
| `serialize-javascript` | copy-webpack-plugin, css-minimizer | 7.1.2 | CommonJS `require` 그대로 |
| `tinypool` | `@docusaurus/core` SSG | 2.2.0 | 동적 `import()` 로 불러 ESM 전용 2.x 도 된다 |
| `uuid` | sockjs(개발 서버) | 11.1.1 | `require('uuid').v4` 그대로 |

상위 패키지가 패치 버전을 요구하게 되면 그 줄을 지우고 `npm install` 뒤 `npm audit` 으로 확인한다. `braces` 는 패치 버전이 없어 남아 있다(빌드 도구의 glob 처리 경로, 입력은 레포의 파일 패턴뿐).
