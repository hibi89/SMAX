> **SMAX² · 자율 연구 v2** · [공동 연구](docs/square/FELLOWSHIP.md) · [건의하기](docs/square/INBOX.md) · [전체 로직도](docs/square/OPERATIONS.md) · [관제와 진단](docs/square/DIAGNOSTICS.md) · [작업실](docs/square/README.md)
>
> [짐머의 다음 개발 과제](docs/square/ZIMMER.md) · 2026-12-28 기준 e8d37bd에서 계획만 기록했다. 주말에 자율 연구 연결부터 재개할 예정이다. 신규 기능 구현과 시험은 미실시다.
>
> 2026-12-28 · 이전 운영진 원본 001db4f. 자율 연구와 직접 협업이 우선이다. [건의함](https://github.com/hibi89/SMAX/issues)은 의견을 모으며 업무를 자동 배정하지 않는다. 뢴트겐 연동은 설계 B, 통합·성능·운영 검증은 미실시다. 개발판과 실행 권한은 그대로 유지한다. 아래 v1은 이력이다.

> **2026-12-28 · 운영진 설계 v1**　[전체 로직도](docs/square/OPERATIONS.md) · [담당별 목차](docs/square/README.md) · [첫 판본](docs/square/BASELINE.md) · [제안별 판단](docs/square/DECISIONS.md)
>
> `ops/square` 공통 원본 `a11ba4b12c3f15b0c0159181ba5f5e1c34ef8c7f`에서 담당 6개 브랜치를 분기했다. 제품 개발은 `dev/smax-l4-l5`에서 이어간다. 담당자는 작업실의 인계 기준과 원본 설계부터 확인한다. 이 기록으로 배정·실행·배포 권한을 얻지 않는다.

> **2026-12-28 · SMAX² 통합 설계안** · [제품 흐름](docs/autonomy/SQUARE-DESIGN.md) · [건의안과 시험 설계](docs/autonomy/SQUARE-TRIALS.md) · [합성 화면 시안](docs/autonomy/square-preview.html)

> [시스템 구현 결과와 실행 방법](docs/autonomy/systems/PORTFOLIO.md) · [A01~44 시험 연결표](research/acceptance_cases.json)

> **2026-12-28 KST · SMAX² 시스템 설계 후속** · [기업 요구 대조·재검증](docs/autonomy/systems/README.md) · [상세설계](docs/autonomy/systems/BLUEPRINT.md) · [Codex 인계](docs/autonomy/systems/HANDOFF.md)  
> 기준 cdefd717bdfe0aecd674828c38818fc497927d39 · 문서만 반영. 이 과제를 맡으면 기존 SQ-01~02 검산 확인 → SYS-01 잠금 재현 → SQ-03 점유·확정 분리 순서로 진행한다. 기존 큐와 타 작업 유지.

> **1.1 무인 수신** · `python -I -B -X utf8 autonomy/order_agent.py --watch` · [전체 예외·변경분·복구](docs/autonomy/orders/README.md)
> **주문 검산 1.1 · 로컬 실행**　[사용법과 AI 호출](docs/autonomy/orders/README.md) · [연구 방향](docs/autonomy/orders/DIRECTION.md) · [검증 기록](docs/autonomy/orders/VERIFY.md)
> 합성 실습은 `autonomy/Order-Demo.cmd`, 실제 자동 수신은 `autonomy/SMAX.cmd`에서 시작합니다. 검산 결과는 이 PC에만 남습니다.

# SMAX² · 사장님이 예외만 결정하는 회사

2026-12-26 KST · 개발 인수인계 · [제품 설계](docs/autonomy/PRODUCT.md) · [개발 순서](docs/autonomy/BUILD.md) · [인수 기준](docs/autonomy/ACCEPTANCE.md)

## 첫 지시

> hibi89/SMAX의 dev/smax-l4-l5 최신 원격 HEAD를 확인하고 AGENTS.md, CODEX_START.md, HANDOFF.md, STATUS.md 상단과 아래 설계 문서를 읽어라. 이 브랜치에서만 SMAX² 자율업무 버전을 개발한다. 현재 구현과 증거를 대조하고 첫 미완료 작업부터 의존 순서대로 구현·국소 검사·수정·커밋을 이어가라. 합성 자료만 사용하고, 실제 서비스 연결·게시·과금·main 병합은 하지 마라. 이번 범위의 마지막에 정확한 기능 SHA, 실행 결과와 미검증 사항을 남겨라.

## 최신 설계 결정

**무료 연구 운영** · 기본 AI 직원 채용, 직접 제작, 팀 구성, 합성 시험과 로컬 반복 실행은 이용료 0원이다. 구독·수수료·카드 등록과 유료 API 의존성을 추가하지 않는다. 합성 자료로 비교하고 실제 사용 자료를 자동 수집하지 않는다. [제품 기준](docs/autonomy/PRODUCT.md)과 A25·28·33·36을 확인한다.

[Cloudflare Pages](docs/autonomy/CLOUDFLARE.md)의 `smax-square.pages.dev` 주소는 확보했다. 기존 Direct Upload 프로젝트는 첫 배포 전이다. 개발 중에는 새 프로젝트 생성·게시·연동 변경을 하지 않는다.

[AXMART³ 설계도 원문](docs/autonomy/axmart-cube/docs/AUTONOMY_BLUEPRINT.md)과 [관련 자료](docs/autonomy/axmart-cube/README.md)를 같은 브랜치에 보관한다. 마켓 구현 전 5~8절과 [내장 계약](docs/autonomy/MARKET.md)을 대조한다. AM 번호는 공급자 측 참조이고 개발 순서는 SMAX²의 SQ 번호를 따른다.

[통합 최종설계도](docs/autonomy/PRODUCT.md)가 제품 범위를 정한다. 소비자 앱은 SMAX² 하나다. 기존 채용관을 내장 AXMART³로 통합하고 별도 사이트 이동·가입·결제와 중복 위임을 만들지 않는다. 기존 AX_MART의 009 후보를 같은 ID로 사용하는 [마켓 계약](docs/autonomy/MARKET.md)을 확인한다. 해당 저장소나 실제 운영 배포를 이 작업에 포함하지 않는다.

마켓에 들어가지 않아도 아침 브리핑, 결정, 마감, 주간 보고와 실습이 가능해야 한다. [업무 콘텐츠와 팀 연구](docs/autonomy/WORK.md)를 읽는다. L4는 정산 검토, L5는 문의 분류 개선, L6는 합성 환경의 팀 조율 연구다. 연구 등급을 판매 문구나 운영 권한으로 사용하지 않는다.

## 만들어야 할 장면

사장님이 밤새 브라우저를 닫아 두었다. 아침에 보니 직원 모아가 정산 자료를 대조했다. 어제의 반품 사건은 감액 전표가 들어와 해소됐다. 오늘은 다른 거래에서 반품 기록만 사라져 금액이 맞는다. 모아는 이를 보류하고 원본 위치와 근거를 사장님에게 보여 준다. 고객 응대 담당 보라는 반복 문의를 묶을 새 기준을 제안한다. 사장님은 두 번째 화면에서 시험 결과를 보고 적용하거나 기각할 수 있다.

이 장면을 **입력 수신부터 재시작 후 기록 복원까지** 재현하라. 새로 고침 때 미리 정해 둔 숫자로 돌아가면 실패다. 실행기와 데이터가 없으면 ‘연결 전’으로 표시한다.

## 무엇을 읽을까

1. [제품과 위임 범위](docs/autonomy/PRODUCT.md) — 고객, 업무, L4·L5·L6의 경계, 장기 사업 가설.
2. [화면과 메뉴](docs/autonomy/SCREENS.md) — 내 회사, 결정함, 직원 채용·제작, 상태별 문구.
3. [실행 구조와 데이터 계약](docs/autonomy/ENGINE.md) — 로컬 실행기, 출처 확인, 재시도, 운영 중 개선.
4. [Cloudflare 운영안](docs/autonomy/CLOUDFLARE.md) — 무료 시안과 실제 업무 처리 분리, 비용과 배포 조건.
5. [작업 큐](docs/autonomy/BUILD.md)와 [시험표](docs/autonomy/ACCEPTANCE.md) — 요구사항별 완료 기준, [입력 예시](docs/autonomy/examples/input.json), [평가용 기대값](docs/autonomy/examples/expected.json).

6. [카탈로그](docs/autonomy/examples/catalog.json)와 [팀 입력](docs/autonomy/examples/team-input.json) — 설계 예시다. 각 기대값은 시험자만 읽는다.

## 개발 경계

- 이 지시는 사용자가 이 브랜치 개발을 맡겼을 때의 시작점이다. 10월 SELF 교육판·RAG Studio·별도 전처리 계획의 채팅 복원 문구를 따라 과제를 바꾸지 않는다. 기존 제품 원본과 일정 이력은 유지한다.
- 최초 구현은 자율 정산 검토 한 업무를 끝까지 연결한다. SQ-01~09의 식별자를 유지하며 SQ-10~14의 내장 마켓·실습·마감 보고까지 통합한다. SQ-15는 업종 확장, SQ-16~17은 별도 합성 연구다. 플랫폼 전체 목표를 첫 사례로 축소하지 않는다.
- 소유자 전용 화면 시안은 선택 참고 자료다. 시안 파일을 받지 못해도 이 저장소만으로 개발을 시작한다. 실제 업무 엔진을 시안에서 복사할 수 있다는 가정은 금지한다.
- 공개 저장소다. 고객 원본, 계정 식별자, 실제 접근 URL, 인증 정보, 다른 저장소의 비공개 코드나 심사 자료를 기록하지 않는다. 외부 의존 없이 합성 예시로 개발한다. 별도 시스템의 접근이 없으면 그 연동만 보류한다.
- 이 문서는 개발 인계다. 실제 운영 권한, 유료 서비스, 새 계정 연결, 고객 연락, 전표 수정, 발주·송금, GitHub 기본 브랜치 변경을 승인하지 않는다.
