import type {ReactNode} from 'react';
import clsx from 'clsx';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import CodeBlock from '@theme/CodeBlock';
import useBaseUrl from '@docusaurus/useBaseUrl';

import styles from './index.module.css';

type Feature = {title: string; when: string; chip: string; headline: string; body: string; keyword: string; icon: ReactNode; to: string};
type Purpose = {question: string; answer: string; to: string};

/* 손으로 그린 24px 라인 아이콘. 색은 currentColor */
const ICON = {
  thought: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3" />
      <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" />
    </svg>
  ),
  proactive: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="7" cy="12" r="3" />
      <path d="M13 8a6 6 0 0 1 0 8M16.5 5a10 10 0 0 1 0 14" />
    </svg>
  ),
  approve: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <path d="m8.5 12.5 2.5 2.5 4.5-5.5" />
    </svg>
  ),
  memory: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 6h16M4 10h11M4 14h16M4 18h8" />
    </svg>
  ),
  team: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="7" cy="14" r="3.5" />
      <circle cx="17" cy="7" r="2.5" />
      <circle cx="17" cy="17" r="2.5" />
      <path d="m10 12.5 4.5-4M10 15.5l4.5 1" />
    </svg>
  ),
};

/* 기능 지도. 두 그룹의 순서는 사이드바 기능소개 순서와 같다. 번호는 그리는 쪽이 매긴다 */
const EXPERIENCED: Feature[] = [
  {
    title: 'Inner Thought',
    when: '답하기 전에',
    chip: '사고',
    headline: '생각이 답보다 먼저다',
    body: '답하기 전에 따로 한 번 생각하고, 그 판단을 기록으로 남긴다.',
    keyword: '판단 기록',
    icon: ICON.thought,
    to: '/concepts/conversation/inner-thought',
  },
  {
    title: 'Proactive Dialogue',
    when: '요청이 없을 때',
    chip: '선제 대화',
    headline: '가치가 분명할 때만 먼저 말한다',
    body: '요청이 없어도 스스로 성찰하고, 말을 걸 가치가 분명할 때만 입을 뗀다.',
    keyword: '성찰 뒤 발화',
    icon: ICON.proactive,
    to: '/concepts/conversation/proactive',
  },
  {
    title: 'Tool & Approve System',
    when: '명령을 실행할 때',
    chip: '도구 · 승인',
    headline: '허락은 한 번, 성공은 절차로',
    body: '한 번 허용한 명령은 다시 묻지 않는다. 성공한 작업은 절차로 남긴다.',
    keyword: '허용한 명령 · 절차',
    icon: ICON.approve,
    to: '/concepts/conversation/tools-and-approval',
  },
];

const UNDERNEATH: Feature[] = [
  {
    title: 'Memory Management',
    when: '대화가 쌓일 때',
    chip: '메모리',
    headline: '네 갈래로 나눠 기억한다',
    body: '사실, 일화, 절차, 작업 패턴을 나눠 기억하고 필요할 때 다시 꺼낸다.',
    keyword: '기억 네 갈래',
    icon: ICON.memory,
    to: '/concepts/memory',
  },
  {
    title: 'Multi agent Orchestration',
    when: '일이 커질 때',
    chip: '오케스트레이션',
    headline: '팀원은 파일 하나로 는다',
    body: '메인 에이전트 옆에 팀 에이전트를 파일 하나로 더하고 서로 일을 맡긴다.',
    keyword: '메인 + 팀 에이전트',
    icon: ICON.team,
    to: '/concepts/multi-agent-orchestration',
  },
];

const PURPOSES: Purpose[] = [
  {
    question: '모델을 바꿔 가며 쓰고 싶다',
    answer: '로컬 모델(Ollama, vLLM)과 클라우드 모델(Anthropic, OpenAI)을 설정 한 줄로 바꾼다.',
    to: '/reference/configuration',
  },
  {
    question: '도구는 쓰되 위험한 명령은 막고 싶다',
    answer: '파일, 셸, 웹 검색을 도구로 쓰고, 위험한 명령은 실행 전에 사람이 승인한다.',
    to: '/concepts/conversation/tools-and-approval',
  },
  {
    question: '먼저 챙겨 주는 비서가 필요하다',
    answer: '흘린 약속을 기억하고, 정한 시각에 알리고, 할 말이 분명할 때만 먼저 말을 건다.',
    to: '/concepts/conversation/proactive',
  },
];

/* HUD 카드 넷. 설명은 docs/start/web-hud.md 의 카드 표를 줄인 것이다 */
const HUD_CARDS: {name: string; body: string}[] = [
  {name: 'AGENDA', body: '예정 작업과 열린 고리, 확인이 필요한 것'},
  {name: 'ACTIVITY', body: '도구 실행, 승인, 세션 전환, 오류 로그'},
  {name: 'SESSIONS', body: '세션 만들기, 전환, 분기'},
  {name: 'CONVERSATION', body: '대화, 사고 흔적, 먼저 건네는 말'},
];

/* docs/agents/new-agent.md 의 순서 넷과 examples/team/scribe.yaml 을 줄인 것 */
const TEAM_STEPS: {title: string; body: string}[] = [
  {title: '정의 파일을 만든다', body: '팀 디렉터리에 <id>.yaml 하나. 파일 이름이 곧 에이전트 id 다.'},
  {title: '이름, 색, 말투, 모델을 적는다', body: 'persona 가 말투를, palette 가 HUD 색을 정한다.'},
  {title: '쓸 도구를 고른다', body: 'tools 에 적은 것만 쓴다. 위험한 도구는 승인을 거친다.'},
  {title: '다시 띄우고 확인한다', body: '서버를 재시작하면 SESSIONS 카드에 새 에이전트가 나타난다.'},
];

const SCRIBE_YAML = `name: S.C.R.I.B.E.
description: 문서 담당. 회의록과 메모를 정리하고 요약한다
quote: Write it down
palette:
  primary: "#8fd3a8"
  accent: "#f0b35f"
persona: |
  너는 차분하고 꼼꼼한 기록 담당 Scribe 처럼 말한다.
  짧은 존댓말이고, 들은 내용을 바꾸지 않는다.
system_prompt: |
  당신은 Scribe 입니다. main 과 같은 팀의 문서 담당입니다.
  - 받은 글을 요약할 때는 원문에 없는 사실을 더하지 않습니다.
tools: [read_file, write_file, list_dir]`;

/* 히어로 장식. HUD 의 조준원, 꺾은 선, 쉐브론을 선 하나 두께로 그린다. 색은 선, 라벨, 주황 세 토큰만 */
function Reticle({className}: {className: string}): ReactNode {
  return (
    <svg className={className} viewBox="0 0 160 160" fill="none" aria-hidden="true">
      <g className={styles.reticleSpin}>
        <circle cx="80" cy="80" r="62" stroke="var(--ash-border)" strokeWidth="1" />
        <circle cx="80" cy="80" r="52" stroke="var(--ash-border)" strokeWidth="1" strokeDasharray="6 10" />
        <path d="M80 18v10M80 132v10M18 80h10M132 80h10" stroke="var(--ash-text-muted)" strokeWidth="1.5" />
        <path d="M80 28a52 52 0 0 1 36.8 15.2" stroke="var(--ash-primary)" strokeWidth="2" strokeLinecap="round" />
      </g>
      <circle cx="80" cy="80" r="30" stroke="var(--ash-border)" strokeWidth="1" />
      <path d="M80 72v16M72 80h16" stroke="var(--ash-text-muted)" strokeWidth="1" />
      <path d="M8 80h18M134 80h18M80 8v18M80 134v18" stroke="var(--ash-text-muted)" strokeWidth="1" />
      <path d="M20 20l14 14M140 20l-14 14M20 140l14-14M140 140l-14-14" stroke="var(--ash-border)" strokeWidth="1" />
    </svg>
  );
}

function HudLine({className, flip}: {className: string; flip?: boolean}): ReactNode {
  return (
    <svg className={className} viewBox="0 0 320 40" fill="none" aria-hidden="true" style={flip ? {transform: 'scaleX(-1)'} : undefined}>
      <circle cx="6" cy="20" r="3" fill="var(--ash-primary)" />
      <path d="M12 20h70l16-12h160" stroke="var(--ash-text-muted)" strokeWidth="1" />
      <path d="M98 8h90" stroke="var(--ash-primary)" strokeWidth="3" />
      <path d="M200 8h24M232 8h8M248 8h4" stroke="var(--ash-text-muted)" strokeWidth="3" />
      <path d="M82 20h30l10 10h60" stroke="var(--ash-border)" strokeWidth="1" />
    </svg>
  );
}

function Chevrons({className, flip}: {className: string; flip?: boolean}): ReactNode {
  return (
    <svg className={className} viewBox="0 0 96 32" fill="none" aria-hidden="true" style={flip ? {transform: 'scaleX(-1)'} : undefined}>
      <path d="M4 2l14 14-14 14M28 2l14 14-14 14M52 2l14 14-14 14" stroke="var(--ash-primary)" strokeWidth="2" strokeLinejoin="round" />
      <path d="M76 2l14 14-14 14" stroke="var(--ash-text-muted)" strokeWidth="2" strokeLinejoin="round" />
    </svg>
  );
}

function pad(n: number): string {
  return String(n).padStart(2, '0');
}

function FeatureGroup({label, items, offset}: {label: string; items: Feature[]; offset: number}): ReactNode {
  const first = pad(offset + 1);
  const last = pad(offset + items.length);
  return (
    <div className={styles.group}>
      <p className={styles.groupHead}>
        <span className={styles.groupLabel}>{label}</span>
        <span className={styles.groupRange}>
          {first} — {last}
        </span>
      </p>
      <div className={clsx(styles.featureGrid, items.length === 2 && styles.featureGridTwo)}>
        {items.map((f, i) => (
          <Link key={f.title} to={f.to} className={styles.feature}>
            <span className={styles.featureMeta}>
              <span className={styles.featureNum}>{pad(offset + i + 1)}</span>
              <span className={styles.featureWhen}>{f.when}</span>
            </span>
            <span className={styles.featureIcon}>{f.icon}</span>
            <span className={styles.featureTitle}>{f.title}</span>
            <span className={styles.featureChip}>{f.chip}</span>
            <span className={styles.featureHeadline}>{f.headline}</span>
            <span className={styles.featureBody}>{f.body}</span>
            <span className={styles.featureFoot}>
              <span className={styles.featureKey}>{f.keyword}</span>
              <span className={styles.featureMore}>자세히 →</span>
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}

export default function Home(): ReactNode {
  return (
    <Layout title="Ash Industry" description="여러 AI 에이전트를 한곳에서 띄우고 지켜보고 맡기는 운영 플랫폼">
      <main className={styles.page}>
        <section className={clsx(styles.section, styles.hero)}>
          <div className={styles.container}>
            {/* 히어로는 라이트에서도 어두운 면이라 다크용 엠블럼만 쓴다 */}
            <img className={styles.emblem} src={useBaseUrl('/img/logo-dark.svg')} alt="" aria-hidden="true" />
            <p className={styles.kicker}>Ash Industry / Operations platform for AI agents</p>
            <h1 className={styles.title}>
              You can make Own your <span className={styles.nowrap}>Multi-Agent.</span>
            </h1>
            <div className={styles.actions}>
              <Link className="button button--primary button--lg" to="/start/install">
                설치하기
              </Link>
              <Link className={clsx('button button--lg', styles.ghost)} to="/concepts/conversation/inner-thought">
                살펴보기 →
              </Link>
            </div>
          </div>
          <span className={clsx(styles.mark, styles.markLeft)} aria-hidden="true" />
          <span className={clsx(styles.mark, styles.markRight)} aria-hidden="true" />
          <Reticle className={clsx(styles.reticle, styles.reticleLeft)} />
          <Reticle className={clsx(styles.reticle, styles.reticleRight)} />
          <HudLine className={clsx(styles.hudLine, styles.hudLineTop)} />
          <HudLine className={clsx(styles.hudLine, styles.hudLineBottom)} flip />
          <Chevrons className={clsx(styles.chevrons, styles.chevronsLeft)} />
          <Chevrons className={clsx(styles.chevrons, styles.chevronsRight)} flip />
        </section>

        <section className={clsx(styles.section, styles.pale)}>
          <div className={styles.container}>
            <header className={styles.partHead}>
              <span className={styles.label}>Main Feature</span>
              <h2 className={styles.sectionTitle}>What is the main?</h2>
              <p className={styles.lede}>아래 5가지 기능을 탑재한 platform을 제공합니다.</p>
            </header>
            <FeatureGroup label="직접 겪는 것" items={EXPERIENCED} offset={0} />
            <FeatureGroup label="그것을 받치는 것" items={UNDERNEATH} offset={EXPERIENCED.length} />
          </div>
        </section>

        <section className={clsx(styles.section, styles.compact)}>
          <div className={styles.container}>
            <header className={styles.partHead}>
              <span className={styles.label}>Who needs the platform?</span>
              <h2 className={styles.sectionTitle}>If you want any of these?</h2>
            </header>
            <div className={styles.purposeGrid}>
              {PURPOSES.map((p) => (
                <Link key={p.question} to={p.to} className={styles.purpose}>
                  <span className={styles.purposeQ}>“{p.question}”</span>
                  <span className={styles.purposeA}>{p.answer}</span>
                </Link>
              ))}
            </div>
          </div>
        </section>

        <section className={clsx(styles.section, styles.deep)}>
          <div className={clsx(styles.container, styles.hud)}>
            <div className={styles.hudText}>
              <header className={styles.partHead}>
                <span className={styles.label}>Web HUD</span>
                <h2 className={styles.sectionTitle}>Show your Agent with HUD</h2>
                <p className={styles.lede}>당신의 Agent를 관리해보세요.</p>
              </header>
              <dl className={styles.hudCards}>
                {HUD_CARDS.map((c) => (
                  <div key={c.name} className={styles.hudCard}>
                    <dt>{c.name}</dt>
                    <dd>{c.body}</dd>
                  </div>
                ))}
              </dl>
              <Link className={styles.hudMore} to="/start/web-hud">
                Web HUD 사용가이드 →
              </Link>
            </div>
            <figure className={styles.shot}>
              <figcaption className={styles.shotHead}>
                <span className={styles.shotDots} aria-hidden="true" />
                <span>main / HUD</span>
              </figcaption>
              <img src={useBaseUrl('/img/agents/ash-hud.png')} alt="main 세션의 Web HUD. 리액터 구체와 AGENDA, ACTIVITY, SYSTEM, SESSIONS, CONVERSATION 카드" />
            </figure>
          </div>
        </section>

        <section className={clsx(styles.section, styles.pale)}>
          <div className={clsx(styles.container, styles.team)}>
            <div className={styles.teamText}>
              <header className={styles.partHead}>
                <span className={styles.label}>Multi agent</span>
                <h2 className={styles.sectionTitle}>Why just one agent?</h2>
                <p className={styles.lede}>당신의 에이전트를 원하는 프로필로 추가해보세요.</p>
              </header>
              <ol className={styles.steps}>
                {TEAM_STEPS.map((t, i) => (
                  <li key={t.title} className={styles.step}>
                    <span className={styles.stepNum}>Step {pad(i + 1)}</span>
                    <span className={styles.stepTitle}>{t.title}</span>
                    <span className={styles.stepBody}>{t.body}</span>
                  </li>
                ))}
              </ol>
              <div className={styles.actions}>
                <Link className="button button--primary button--lg" to="/agents/new-agent">
                  팀 에이전트 추가하기
                </Link>
                <Link className={clsx('button button--lg', styles.ghost)} to="/start/install">
                  먼저 설치하기 →
                </Link>
              </div>
            </div>
            <div className={styles.teamCode}>
              <CodeBlock language="yaml" title="~/.ash/team/scribe.yaml">
                {SCRIBE_YAML}
              </CodeBlock>
            </div>
          </div>
        </section>
      </main>
    </Layout>
  );
}
