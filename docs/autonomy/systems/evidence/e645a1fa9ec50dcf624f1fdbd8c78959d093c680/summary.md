# SYS-02 · 계산 중에도 정지를 확정할 수 있는 실행기

2026-12-28 03:14 KST · SQ-01~05 / R01~05 / A01~10, A14의 실행기 범위 · SYS-07 기준선
- 기준 `aec8afb9814e3e6b3ad34d2524ebe02d3177f95a` · [정산 오류 수정](../0881c4a62d4bce6902785253bef059c8dfed5cd3/summary.md)
- 기능 `e645a1fa9ec50dcf624f1fdbd8c78959d093c680` · [264행 원시 측정](metrics.jsonl)
- Windows 11 빌드 26300, Python 3.11.9, SQLite 3.45.1. 같은 PC, 동일 임시 볼륨, 같은 5행 합성 CSV. 실행 전후의 모아 모듈은 서로 다른 소스 트리다.

```mermaid
flowchart LR
  D[위임과 회차 검사] --> C[짧은 점유 쓰기]
  C --> P[파일 판본 고정]
  P --> W[잠금 밖 계산과 검산]
  W --> F{소유자 · 세대 · 기한 · 승인 · 입력}
  S[사용자 정지 · 취소] --> X[진행 세대 무효화]
  X --> F
  F -->|무효| N[결과 폐기]
  F -->|유효| Y[검토본과 사건과 큐 동시 확정]
  Y --> R[읽기 전용 재개봉]
  C -->|소유자 종료| T[임대 만료]
  T --> C
```

## 재현과 반증

기능 SHA에서 별도 기준 작업 트리를 만든다. 로컬 실행 도구는 Python 표준 라이브러리만 사용한다. 아래 출력 파일은 새 파일명을 써야 한다.

```powershell
git worktree add --detach ../sys-baseline aec8afb9814e3e6b3ad34d2524ebe02d3177f95a
cd autonomy
python -B -m unittest -v test_moa test_follow test_night test_orders test_order_feed test_ledger test_runtime test_publication
python -B probe_upgrade.py --baseline ../../sys-baseline
python -B compare_runtime.py --baseline ../../sys-baseline --out "$env:TEMP/smax-new-locks.jsonl" --repeat 10
python -B -c "import compare_runtime as c,json,sys; print(*c.summary([json.loads(x) for x in open(sys.argv[1])]), sep=chr(10))" "../docs/autonomy/systems/evidence/e645a1fa9ec50dcf624f1fdbd8c78959d093c680/metrics.jsonl"
```

구판→신판→신판→구판 순서. 블록마다 경로·조건별 준비 1회와 본시험 10회를 분리했다. 24개 준비 행 제외 후 240개다. 경로·조건·판본별 n=20. p50과 p95는 오름차순 ceil(n×p)번째다. 단독은 실행기 호출부터 반환까지다. 정지는 compute 진입 신호 뒤 실제 pause 명령을 호출하고, 최대 200ms 동안 계산 반환을 막는 조건이다. 먼저 정지가 끝나면 즉시 해제한다. 정상 환경의 장애 빈도나 평균 계산 시간을 추정할 수 없다.

|경로|지표|구판|신판|
|---|---|---:|---:|
|예약|두 번째 쓰기 SQLITE_BUSY|20/20|0/20|
|수동|두 번째 쓰기 SQLITE_BUSY|20/20|0/20|
|예약|정지 응답 p50 / p95 ms|275.4943 / 287.2962|12.6200 / 18.4042|
|수동|정지 응답 p50 / p95 ms|268.8691 / 300.5104|11.6165 / 13.4596|
|예약|정지 요청 후 먼저 발행된 결과|20|0|
|수동|정지 요청 후 먼저 발행된 결과|20|0|
|예약|단독 p50 / p95 ms|11.3732 / 12.6907|21.3845 / 29.1868|
|수동|단독 p50 / p95 ms|11.4763 / 14.4672|26.5965 / 30.4297|

기존 경합은 열려 있는 별도 연결의 busy_timeout=0에서 BEGIN IMMEDIATE가 즉시 거절되는 현상이다. 거절까지의 짧은 시간은 잠금 보유 시간이 아니다. 신판 정지 선행 40회에서 jobs와 case_log 각각 0건. 단독과 쓰기 탐침은 매회 한 건, 95개와 +120,000원, RT1·I11을 확인했다. 단독 중앙값에 예약 약 10ms, 수동 약 15ms가 추가됐다. 쓰기 경쟁을 숨기는 타임아웃 연장과 WAL만 켜는 대안은 이전 소유자의 확정 권한을 차단할 수 없어 제외했다. 메모리 브로커는 복구할 상태가 두 곳으로 늘어나서 이번 로컬 범위에서 제외했다.

## 실패 주입과 복귀

- 원장·예약·주문 피드 등 Python 72 PASS, exit 0. 앞선 40건을 포함한다. 최초 수정 중 점유 인자 누락과 시험의 가상 시계 불일치를 발견하고 수정했다.
- A08, A10. 미수신만 30분 간격 최대 3회 추가 확인, 11시 KST 우선 마감. 헤더만 제공한 완전한 원장은 EMPTY, 0바이트·형식·크기 오류는 INVALID, 계산기 예외는 FAILED. 교체된 자료는 CHANGED로 격리하고 명시적 재확인 시 prior_run을 남겼다. 저장 검증 실패는 계산 오류와 구분해 한 번만 복구를 시도한다.
- A09, A14. 실행기 두 개, 실제 하위 프로세스 점유 후 종료, 결과 쓰기 도중 종료, 커밋 후 종료를 순서대로 주입했다. 임대 60초, 갱신 주기 20초, 재점유 세대 3, 업무 처리 1건. 중지·취소·시계 역행·만료 뒤 종전 소유자의 결과는 0건이었다. 정지 전에 확정한 한 건은 유지했다. 앞선 프로세스 종료는 PC 전원 손실 실험을 대체하지 않는다.
- A10. 단독 CLI의 파일 묶음은 같은 볼륨에 준비하고 마지막에 영수증을 교체한다. 첫 교체 직전·직후와 영수증 교체 후에 자식 프로세스를 종료했다. 미확정 상태에서 verify는 실패했고 recover가 지문을 확인한 뒤 한 결과로 복구했다. 한 바이트라도 기대와 다르면 QUARANTINED에 둔다. 손상 파일을 정상 파일로 덮지 않았다.
- 사본 리허설은 구판에서 직접 만든 합성 DB에만 시행했다. 원본 지문 불변. 완료·취소·대기 각 한 건에서 대기 한 건만 추가 취소되고 DRAFT로 돌아갔다. 과거 ID 두 건의 검토본과 해시, 예약 키, 구판 읽기를 재시작 두 번에 걸쳐 대조했다. 기존 DB에 새 스키마를 자동 설치하지 않는다.
- 이상이 있으면 신규 입력을 중지하고 별도 사본에서 무결성과 검토본 지문을 대조한다. 독립 CLI는 `moa.recover(folder)`로 검증된 준비본만 이어간다. 격리된 자료는 원본 보존 후 유효 백업에서 새 폴더에 복원한다. 구판은 구 DB에서, 신판은 승인 재확인 뒤에만 사용한다.

## Windows 실제 화면 확인

기능 SHA에서 로컬 Edge와 Playwright를 사용했다. autonomy에서 `python -B moa.py --no-open` 실행 후 산출 HTML과 임시 출력 폴더를 아래 명령에 전달했다. 모두 exit 0.

- `python -B check_ui.py <HTML>` 1440·390·320px, 오프라인 예제 대조
- `python -B test_local.py <OUT>` 1440·390px, 위임·재실행·정지·중복·다운로드
- `python -B check_follow_ui.py <OUT>` 1366·360px, 해소와 재개
- `python -B check_orders_ui.py` 주문 원장만 별도 합성 검사. 미인증 거부와 세 너비
- `python -B check_night_ui.py <OUT>` 창과 UI 서버 종료 후 실제 분 경계 예약 완료, 재접속과 확인. 테스트 임시 경로에서 72.14초

선행 화면 결과만 포함한다. 신규 통합판 화면은 후속 단계에서 다시 검사한다.

브라우저 내 확인과 검증자 독립성은 별개다. 개발자 작성 검사와 정답 별도 산식만 수행했다. 독립 검수, A23 두 번째 장비, 실서비스, 유료 호출, 운영 마이그레이션, 모델 및 GPU 성능은 NOT_RUN. 공식률 UNASSESSED.
