# 모아 정산 검토 · SQ-01 / SQ-02 개발 기록

저장소 루트에서 Python 3.11로 아래 명령을 실행한다.

    python autonomy/moa.py
    python -B autonomy/test_moa.py
    npm test

기본 실행은 합성 예제만 읽고 매번 독립된 임시 폴더에 SQLite와 검토본을 만든 뒤 index.html을 연다. --no-open은 주소만 출력한다. 네트워크가 필요 없다. 선택형 화면 검사는 Playwright와 Edge가 설치된 환경에서 python autonomy/check_ui.py <index.html의 절대경로> 로 실행한다. 캡처는 HTML 옆에 생긴다.

- review.json은 회차별 결과, open.json은 각 가상 회차별 미결, proof.json은 해당 전표다. 서로 다른 분기를 합산하지 않는다. receipt.json에는 합성 기간과 로컬 생성 시각 및 파일 지문이 있다. 지문은 변조 방지 서명이 아니다.
- BASE 관측값은 RT1 반품 5개, 순입고 95개, 2,280,000원, I11 청구 2,400,000원, 차액 +120,000원이다. CREDIT만 해소했다. LOST_RETURN과 REWRITE는 각각 소실과 변경으로 보류했다. MISSING은 순입고만 표시하고 BAD_UNIT은 계산을 보류했다.
- 개발자 회귀 6개 통과. A01~07 관련 예제, 재수신, 상충, 참조·단위 오류, 타 발주 이동, 감액 취소와 재개, 검토본 재개봉과 불일치 거부를 시험했다. 기존 Node 6개 통과. Edge 1440×940, 390×844, 320×640에서 6회차 선택, 근거, 범위, 초기화 확인.
- 독립 인수 A01~44 NOT_RUN. 전체 완성률 UNASSESSED. 고정 예제용 화면이다. 외부 원장 수신, 승인 이력, 장기 실행·복구, 기기 실측, 역할 검증, 지급 및 배포는 미실행이다. 다음에는 A07의 결정 보존과 회차 중단·복구를 추가한다.
