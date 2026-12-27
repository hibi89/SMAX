# SYS-01 · 모아 정산 기준선

2026-12-28 03:01~03:05 KST · SQ-01~03 / R01~03 / A01~10 · 작성자 재현
기준 `aec8afb9814e3e6b3ad34d2524ebe02d3177f95a` · 기능 `0881c4a62d4bce6902785253bef059c8dfed5cd3`

기존 작업 폴더는 cdefd717과 인계 문서의 미커밋 변경이 있어 보존했다. 원격 최신은 기준 대비 문서 6개만 변경됐다. 최신 원격을 별도 복제해 원본과 분리했다. 기존 Windows 사용자 경로와 운영 자료에는 접근하지 않았다.

## 실행 범위

Windows 11 빌드 26300, Python 3.11.9, SQLite 3.45.1, Node v24.22.3, 임시 폴더, 공개 합성 예시 v1. Windows API의 커널 표기는 10.0이다. [실행 원본](../../HANDOFF.md)의 명령을 최신 소스 변경 전에 그룹별로 분리했다.

|위치|명령|관측|
|---|---|---|
|autonomy|python -B -m unittest -v test_moa test_follow test_night test_orders test_order_feed|40 PASS, exit 0. Windows msvcrt 자식 실행 포함|
|research|python -B -m unittest -v test_research|4 PASS, exit 0|
|루트|node --test cloud/test.mjs cloud/test-brief.mjs cloud/test-drive.mjs cloud/test-inbox.mjs cloud/test-sovia.mjs cloud/test-stock.mjs|28 PASS, exit 0|
|루트|node --test tests/core.test.mjs|6 PASS, exit 0|

이 78건에 새 잠금 시험은 없다. 구판에서 계산 진입 후 같은 파일의 별도 연결로 BEGIN IMMEDIATE를 무대기 시도한 결과 수동과 예약 모두 SQLITE_BUSY 3/3이었다. 계산 해제 후 각각 검토본 한 건이 남았다. [동일 기기 교차 비교](../e645a1fa9ec50dcf624f1fdbd8c78959d093c680/summary.md)에서 표본을 확대했다.

## 정답·오류·수정

`python -B -m unittest -v test_ledger`를 수정 전 소스와 함께 실행했다. 9개 메서드 중 A02와 영수증 검사에서 실패 5건, 예외 1건이 나왔다. 하위 사례 수가 포함돼 있다. 동일 전표가 한 번 더 들어오면 별도 결과가 생겼다. 지급 수, 월, 사업장, 생성 시각 변조가 검출되지 않았고 미등록 ID에서 TypeError가 났다. 검산 통과 후에만 전표 집합을 표준화하고, 읽기 전용으로 다시 연 DB의 원장 및 결과와 영수증 전체를 대조한다. 미등록 ID는 검증 실패로 처리한다.

`python -B -m unittest -v test_moa test_ledger test_follow test_night` 재검사 28 PASS, exit 0. Decimal 별도 산식은 원시 CSV로부터 계산하고 제품 함수와 expected.json을 호출하지 않는다. 시드 317로 12개 변형을 만들었다.

|시험|관측|
|---|---|
|A01|순입고 95개, 공급가 2,280,000원, 청구 2,400,000원, 차액 120,000원. RT1과 I11 보존|
|A02~03|동일 중복은 한 결과. 충돌·단위·수량·품목 오류는 값 발행 차단. 합성 보고서의 HOLD_CONFLICT는 양쪽 전표 보존|
|A04~05|추적 결정 뒤 감액 C1은 CLOSED, 반품 삭제는 HOLD_EVIDENCE, 원청구 수정은 HOLD_REVISION. 세 차액 모두 0원|
|A06|한 전표 이동 전후 합계 120,000원 유지. 변경 후 행별 +1,560,000원과 −1,440,000원|
|A07|OPEN → TRACKING → CLOSED → OPEN → CLOSED 순서. 취소 뒤 같은 금액의 재수신은 새 판본. 지급 0건|

금액 대조와 별도 검수자는 구분한다. 제3자 독립 인수, 두 번째 장비, 실서비스와 실고객 자료는 NOT_RUN. 이 기록은 출시 판정에 쓰지 않는다.
