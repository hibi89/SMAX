# 개발 큐와 재사용 지도

[시작점](../../CODEX_START.md) · [시험표](ACCEPTANCE.md)

## 기준 소스

| 원본 브랜치 · 확인 커밋 | 확인할 것 |
|---|---|
| [main](https://github.com/hibi89/SMAX/tree/a562e44de222b9de126b0b5da5e5ad9c02e913a2) | 이 개발 브랜치의 분기점. site/core.mjs, site/templates.mjs, tests와 기존 정책을 보존한다. |
| [frontend](https://github.com/hibi89/SMAX/tree/52e8a54f676a015e9fbee58def89e1cb84656d72) | public-site와 SELF 분리, 기존 내보내기·검수 방법 참고. 새 L4·L5 시안과 다르다. |
| [backend](https://github.com/hibi89/SMAX/tree/5ec4a526b8d1ca90f7e2e4f846cee8cab6a7c868) | CSV 헤더 안전 회귀 검토. |
| [preprocessing](https://github.com/hibi89/SMAX/tree/3830cb276f560d58e8181ba384d9cbe64815737c) | 전처리 흐름과 지원 파일 범위 확인. |
| [기존 매핑 실험](https://github.com/hibi89/SMAX/tree/7cb1a268ad35f53ca1f6b3175448cf32de8f2b37) | site/owner.html, preprocessing/generic-csv.mjs, self-owner-mapping.mjs, self-owner-delivery.mjs와 PREPROCESSING_HANDOFF.md의 기기·검사 범위 확인. |

위 SHA는 출발점이다. 매번 최신 원격 및 차이를 보고 필요한 인터페이스만 재사용한다. 다른 브랜치 통합, 이력 덮어쓰기, 비공개 MatchDesk 코드 복제는 계획에 없다. 기존 PREP 시험 통과를 이 제품의 인수 결과로 옮기지 않는다.

## 작업 경계와 순서

신규 제품은 이 브랜치의 autonomy/ 아래에 격리한다. 아래 경로는 그 하위의 권장 작업 범위다. 각 작업의 해당 tests/와 docs/autonomy/ 진척 기록, 루트 STATUS·HANDOFF 상단을 함께 관리한다. 기존 식별자는 교체하지 않는다. 아래 표의 SQ는 새 자율업무판 전용 식별자다.

| SWU / 요구 | 선행 | 경로 | 완료 후보가 되려면 | 인수 |
|---|---|---|---|---|
| SQ-01 / R01 | 없음 | runner, ledger, cli | 합성 원장 수신부터 순입고 검산·사건 저장·근거 포함 검토본 재개봉까지 한 명령으로 실행 | A01~03 |
| SQ-02 / R02 | 01 | ledger, runner | 정정 회차를 이전 사건에 연결. 변경·소실·재개를 분리하고 중복 처리 차단 | A04~07 |
| SQ-03 / R03 | 01,02 | scheduler, runner | 브라우저 없이 예약, 미도착 재시도, 기한 경과 인계, 종료 복구 | A08~10 |
| SQ-04 / R04 | 01,02 | api, decisions, web | 결정함에서 원본 근거 확인 및 위임, 중복·오래된 요청 차단, 권한 재검사 | A11~12 |
| SQ-05 / R05 | 03,04 | web, reports | 사장님 홈, L4 시간선, 검색·알림·기록, 검산 보고서, 정지·재개 연결 | A13~15 |
| SQ-06 / R06 | 04 | employees, web | 직원 채용·제작, 권한 미리보기, 지원 여부, 시뮬레이션 후 위임 고정 | A16~17 |
| SQ-07 / R07 | 02,04 | improvement, fixtures | 문의 원문 보존, 관찰 이력에서 후보 추출, 별도 자료로 현행·후보 비교 | A18~19 |
| SQ-08 / R08 | 05,07 | improvement, web | L5 승인·기각·복원, 다음 회차 성과 확인, 오류 시 자동 중단과 재검토 | A20~21 |
| SQ-09 / R09 | 05,06,08 | web, packaging, tests | 로컬 설치본과 공개 가능 예시 빌드 분리, 회귀, 복원, 화면·접근성 검증 | A22~24 |

## 코덱스 첫 작업

1. GitHub 최신 HEAD, 저장소 지침과 큐를 확인한다. 이전 프로젝트에 있던 작업 파일과 작업자 변경을 보존한다. 기존 테스트의 명령과 실행 가능 여부부터 기록한다.
2. 첫 실행에서는 SQ-01을 수직으로 연결한다. CLI 입력은 examples/input.json의 원장 사건 BASE다. 임시 디렉터리 안에만 DB와 보고서를 만들고 지급·네트워크·외부 쓰기 없이 실행한다. 실행기에 expected.json을 넘기지 않는다.
3. 같은 사건을 별도 DB 복사본에서 각각 재생해 CREDIT와 LOST_RETURN이 다르게 끝나는지 입증한다. 새 회차마다 입력·결과·증거를 대조한다. 이후 SQ-03과 SQ-04, 다음 준비된 업무까지 이어간다.
4. 구현 명령은 프로젝트에 맞춰 만들고 README에 Windows PowerShell에서 복사할 수 있는 정확한 설치·실행·시험·중지 명령을 남긴다. 아직 생성되지 않은 명령을 실행 성공으로 쓰지 않는다.
5. 작업 단위별로 실제 경로, 정상·실패 실행 결과, 수정 사유와 정확한 기능 SHA를 기록한다. 독립 검수와 전체 회귀·실기기 복원은 별도 보고한다. 개발차단이 생겨도 다른 준비된 단위는 진행한다.

## 후속 확장

직원별로 입력 계약, 원본 추적, 판단 규칙, 실패·복구·위임 범위, 독립 기대값을 가진 업무 모듈을 만든다. 다음 후보는 재고 부족 발주안, 고객 문의 회신 초안, 주말 캠페인 초안이다. 외부 전송과 실제 구매는 계속 분리한다. 여러 회사의 원격 상태판, 결제, 앱 마켓, 자동 업데이트, 실제 학습과 범용 에이전트 실행은 별도 설계·검증이 필요한 장기 과제다. SQ-01~09를 모두 통과해도 전체 구상이 끝났다고 표시하지 않는다.
