# Codex 인수인계 · SMAX² 시스템 설계

2026-12-28 KST · hibi89/SMAX · dev/smax-l4-l5  
기능 검토 기준 `cdefd717bdfe0aecd674828c38818fc497927d39` · [분석·시험](README.md) · [상세설계](BLUEPRINT.md)

## 한 문장으로 시작

> SMAX² 시스템 설계 후속 개발을 맡아 dev/smax-l4-l5 최신 원격 HEAD와 이 인계의 기준 차이를 먼저 확인하고, 기존 SQ 의존성을 지키면서 SYS-01의 검산·잠금 재현부터 실제 구현, 수정, 재시험, 안전한 커밋과 인계까지 이어가라.

이 문서 커밋은 설계 전달이다. 사용자가 이 작업을 맡기면 실행한다. 연구 피드·기존 개발자·다른 작업방의 진행을 덮지 않는다.

## 처음 15분에 확인할 것

1. 현재 작업 트리의 미커밋 변경, 원격 브랜치와 SHA를 기록한다. 변경 중인 파일을 reset·clean·stash하지 않는다. 충돌이 있으면 최신 원격에서 별도 작업 폴더로 분리한다. 동일 ref에 동시 쓰지 않는다.
2. 중앙 kmong-productization 최신 정책(검토 기준 b96cd27daec2870d7635a1ccbda0e2b230aeabb9), 루트 AGENTS → HANDOFF → STATUS → CODEX_START → [제품](../PRODUCT.md)·[실행](../ENGINE.md)·[큐](../BUILD.md)·[시험](../ACCEPTANCE.md) → 위 두 문서와 실제 소스를 읽는다. 10월 SELF와 주문 검산 1.1, AXI 연구를 구분한다.
3. 기준 대비 바뀐 SQ, 담당자, 테스트 근거를 갱신한다. 별도 연구 현황은 [AXI 기록](../../../research/AXI.md)과 axi-feed/index.json의 source·n·run·at로 본다. 과거 시작 문구만으로 배포 여부를 판단하지 않는다. 실제 운영 SHA는 미확인이다.
4. 사용자 데이터 경로 대신 임시 폴더로 격리한다. OS, Python, Node, sqlite 버전과 명령의 종료 코드를 기록한다. 로컬 Python 3.11·Windows 11 우선, VM/WSL/Docker 없이 진행한다. 테스트를 위해 실제 SMAX.cmd, 주문 watch, 클라우드 배포, Actions 수동 실행을 하지 않는다.

## 기준 시험 명령

저장소 루트의 PowerShell 5.1에서 실행한다. 로컬에 있는 Python 3.11 실행 파일을 사용하고 버전을 확인한다. 각 명령의 결과를 개별 기록하며 한 묶음의 실패를 마지막 명령의 성공으로 덮지 않는다.

```powershell
git status --short --branch
git fetch origin dev/smax-l4-l5
git rev-parse HEAD
git rev-parse FETCH_HEAD
git diff --stat cdefd717bdfe0aecd674828c38818fc497927d39 FETCH_HEAD
python --version
node --version
python -c "import sqlite3; print(sqlite3.sqlite_version)"
Push-Location autonomy
try {
    python -B -m unittest -v test_moa test_follow test_night test_orders test_order_feed
} finally { Pop-Location }
Push-Location research
try {
    python -B -m unittest -v test_research
} finally { Pop-Location }
node --test cloud/test.mjs cloud/test-brief.mjs cloud/test-drive.mjs cloud/test-inbox.mjs cloud/test-sovia.mjs cloud/test-stock.mjs
node --test tests/core.test.mjs
```

Linux 재점검에서 전체 78건 중 77건 통과. Windows 전용 msvcrt가 없어 test_windows_worker가 실패했다. Windows에서 원본 그대로 먼저 실행한다. Linux에서 통과시키려는 목적으로 테스트를 제거하거나 임의로 PASS 처리하지 않는다. 화면 시험은 Playwright·Edge 준비 상태와 각 check 스크립트의 인자·출력 경로를 확인한 뒤 별도 수행한다. 위 명령은 모든 수용조건을 검사하지 않는다.

## 구현 순서

|순서|실제 작업|완료 증거와 중단점|
|---|---|---|
|1 · SYS-01|SQ-01/02의 실행·복원·검산 경로를 재현한다. A01~07의 누락 경로를 먼저 수정한다. [잠금 재현](BLUEPRINT.md#lock-probe)을 회귀 시험으로 만든다|기존/변경 코드별 오류와 SHA, 두 DB 연결의 실행 순서, 0원 두 사례의 서로 다른 판단. 재현만으로 구현 완료 처리 금지|
|2 · SYS-02|night.tick에서 점유와 결과 확정 사이 계산을 분리한다. 먼저 한 슬롯의 정상/정지/만료를 끝까지 잇고 수동 실행, 재시작, 중복 회귀로 확장한다|정지 응답이 계산 종료를 기다리지 않고 취소가 이기면 산출물 0. 늦은 결과 거절, 재개 시 검토본 1개. 기존 주문 피드 소비자와 구 ID 보존|
|3 · SYS-03/04|SQ-04에 범위·요청 ID·위임 판본을 연결하고 SQ-05 화면과 마감 요약에 같은 판정을 노출한다. SQ-06/10/11의 채택·철회는 각 선행 충족 후에만 구현한다|A11~17·25~33 해당 행에 실제 호출과 화면 증거. 인증 주체가 없으면 다사업장 실운영은 HOLD|
|4 · SYS-05|SQ-07/08의 제안, 별도 평가, 승인과 퇴행 복귀. SQ-09 및 12~14의 설치·마감·실습·통합 시험을 기존 DAG대로 닫는다|A18~24·31~37. 정답 분리, 별도 PC 복원과 접근성, 오프라인 재시작은 실제 실행 여부 표시|
|5 · SYS-06/07|SQ-15 뒤 SQ-16~17 합성 팀 대조. 계측과 기준선은 앞 단계부터 수집한다. 모델은 선택 시험으로 분리한다|A38~44. 단독 대비 이득이 없으면 기각. GPU·추론 장비가 없으면 해당 실험만 NOT_RUN|

기능마다 [상세설계](BLUEPRINT.md)의 경로 안에서 실제 호출자부터 저장·화면·실패 처리까지 구현한다. 실측과 코드가 제안과 다르면 더 작은 변경으로 같은 조건을 충족하고 이유를 기록한다. 현행 범위 축소나 보안·권한 변경, 실제 DB 이전은 임의로 하지 않는다.

## 증거와 복귀

- 권장 위치는 docs/autonomy/systems/evidence/기능SHA/ 이다. summary.md에 SWU·R·A, 환경, 명령, 입력 판본, 기대·실측, 상태와 복구 결과를 쓴다. 합성 원시 수치는 metrics.jsonl로 분리한다.
- 예시 형식(실측 아님) `{"case":"pause_first","run":"demo-01","attempt":1,"worker_slots":1,"queue_ms":null,"commit_ms":null,"published":null,"reason":"NOT_RUN"}`. 원시 비밀·개인정보·PC 경로, 실제 원장, 토큰 및 외부 계정 정보를 커밋하지 않는다.
- 기록 원장 변경은 임시 사본에서만 수행하고 기존 판본으로 재개봉한다. 중복, 손상, 권한 누출, 정지 무시가 발생하면 신규 실행을 끄고 기존 경로를 복원해 재시험한다. 권한 확대나 운영 데이터 수정이 필요한 부분만 HOLD한다.
- 기능 SHA와 문서 SHA를 구분한다. STATUS·HANDOFF 상단에 KST, 경로, 명령과 PASS/FAIL/SKIP/NOT_RUN, 남은 결함, 다음 작업을 남긴다. 독립 검수자와 자료가 없으면 독립 검수 NOT_RUN. 원격 반영 후 HEAD와 파일을 다시 대조한다.
- main과 feed 브랜치, 외부 저장소, 고객 자료, 실서비스, 배포·연동·비용·권한 설정은 건드리지 않는다. 기존 지침과 사용자 승인 범위를 지킨다.
