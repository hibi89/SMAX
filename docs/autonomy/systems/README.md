# SMAX² 시스템 설계 검토와 기업 요구사항 대조

2026-12-28 KST · [코드 기준 cdefd717bdfe0aecd674828c38818fc497927d39](https://github.com/hibi89/SMAX/tree/cdefd717bdfe0aecd674828c38818fc497927d39) · dev/smax-l4-l5  
[상세설계](BLUEPRINT.md) · [코덱스 인계](HANDOFF.md) · [기존 제품](../PRODUCT.md) · [시험표](../ACCEPTANCE.md)

**첫 투자 대상은 실행 중에도 사장님이 위임을 멈출 수 있는 예약 처리다.** 이미 있는 정산·결정·주문 검산 흐름으로 검증한다. 직원 수, UI 카드 수, 에이전트 명칭을 늘려도 이 문제는 풀리지 않는다. 다음으로 두 업무가 같은 PC에서 동시에 돌아도 결과가 섞이지 않는지, 새로운 실행 방식이 단순 규칙보다 어떤 조건에서 유리한지 입증한다.

## 현재 구현과 남은 증거

이 표는 코드 경로를 확인한 부분 점검이다. [기존 큐](../BUILD.md)의 선행 관계와 R01~17, A01~44의 독립 판정을 보존한다. 아래 시험 수를 공식 구현률이나 인수율로 환산하지 않는다. 둘 다 UNASSESSED.

|대상|코드에서 확인한 동작|다음 확인 또는 개발|
|---|---|---|
|SQ-01~02 · A01~07|[moa.py](../../../autonomy/moa.py) 검산·산출물, [local.transact](../../../autonomy/local.py) 수동 실행과 직전 지문 비교, [follow.py](../../../autonomy/follow.py) 근거 변경과 사건 이력|직전 자료와의 중복, 과거 판본의 재등장, 새 정정 회차를 구분하는 독립 원장 시험. 로컬과 클라우드 판정 차이 확인|
|SQ-03 · A08~10|[night.tick](../../../autonomy/night.py) 일회·일일 예약, 결측 재확인, 기한 인계, SQLite 기록. [시험](../../../autonomy/test_night.py)에 두 스레드 경합과 중단 포함|긴 연산 중 쓰기 잠금 관찰. 작업 임대·늦은 결과 배제·복수 직원의 공정성은 별도 입증 필요|
|SQ-04~06 · A11~17|루프백 POST /local, Host·Origin 검사, rev 및 version 대조, 고용→시험→승인→정지. employee 테이블은 id=1 고정. [화면](../../../autonomy/local.js)과 [아침 요약](../../../autonomy/morning.js) 존재|한 직원의 상태 전이를 다사업장 권한이나 여러 직원의 실행 격리로 인정할 수 없음. 조회 경로까지 범위 검증 필요|
|주문 검산 1.1|[orders](../../../autonomy/orders.py)와 [feed](../../../autonomy/order_feed.py)의 수신·페이지·증분·감사, [agent](../../../autonomy/order_agent.py) 별도 프로세스. [기존 Windows 증거](../orders/VERIFY.md)|status는 요약이다. pending 끝까지 또는 고정 consumer sync 뒤 audit. 예약 원장과 별개이므로 더블 실행기와 커서 복구를 구분|
|클라우드 경로 · SQ-05/12/15 관련|[worker](../../../cloud/worker.mjs) office.seq 조건부 저장·예약, [inbox](../../../cloud/inbox.mjs) 수신, [stock](../../../cloud/stock.mjs) 재고·초안, [brief](../../../cloud/brief.mjs) 집계, [sovia](../../../cloud/sovia.mjs) 내부 근거 대조|JS와 Python 구현이 별도다. 공통 입력으로 의미 일치부터 검사. 동일 DB 내부 대조는 외부 독립 감사가 아님. 실제 발주 금지|
|SQ-07~09 · A18~24|문의 개선·승인·복구 계획과 합성 예시, 일부 로컬 화면 검사 스크립트 존재|보라의 관찰→후보→분리 평가→승인→퇴행 복원 전체 경로와 별도 Windows 복원은 미확인|
|SQ-10~14 · A25~37|[내장 마켓 계약](../MARKET.md), [카탈로그](../examples/catalog.json), 브리핑 일부|직접 제작·채택·철회·주간 마감·실습·일곱 메뉴·7일 오프라인을 한 설치본에서 재현한 증거 부족|
|SQ-15~17 · A38~44|재고 계산 및 역할 협업 일부, [팀 입력](../examples/team-input.json)과 연구 설계|업종별 실제 산출물, 동적 팀 편성·재계획·중단 복원·독립 비교는 미확인. L6는 합성 연구|
|원격 연구·기억|[연구실 기록](../../../research/AXI.md)과 [실험기](../../../research/axi_trial.py), 타이머·릴레이·감시 및 피드 존재. [기억 계획](../MEMORY-PLAN.md)은 별도|고정 공개 계산 경로. 실제 LLM·GPU 추론, 멤버 자동 동기화, 실시간 토론, 휴대폰 인증·발송을 입증하지 않음|

### 재실행 결과

임시 Linux 작업공간에 위 커밋에서 필요한 텍스트 파일만 복사하고 Git blob 지문으로 대조했다. Python 3.12.16, Node 24.24.0. 브라우저·외부 서비스·실사용 자료 없이 실행했다.

|작업 위치|명령|관측|
|---|---|---|
|autonomy|python3 -B -m unittest test_moa test_follow test_night test_orders test_order_feed|39 통과, 1 실패. test_night.Night.test_windows_worker 자식 프로세스의 msvcrt 모듈 부재. Windows에서 재실행 필요|
|research|python3 -B -m unittest test_research|4 통과. 연구 수집기 검사 범위|
|루트|node --test cloud/test*.mjs|28 통과. 원격 Worker와 D1 실운영 미검증|
|루트|node --test tests/*.test.mjs|6 통과. 기존 SELF 회귀|

총 78건 중 77 통과, 1 실패. 기존 문서의 40건 및 34건과 중복 합산하지 않는다. 루트 npm test만 실행하면 cloud와 Python을 놓친다. 실제 Windows 11/Python 3.11, Edge, 복구 장치, 전체 CI, 운영 배포 상태 대조, 독립 감사는 이번 검토에서 NOT_RUN.

### 추가 관측 1 · 왜 예약부터 다루는가

기존 Night 테스트의 임시 회사에서 demo 한 건을 예약했다. compute 진입 직후 이벤트로 계산을 멈추고 **이미 열린 두 번째 연결**의 busy_timeout을 0으로 설정한 뒤 BEGIN IMMEDIATE를 시도했다. 3회 모두 SQLITE_BUSY, 계산 재개 후 각 jobs=1. 기본 연결의 대기값은 8초다. 무대기 탐침으로 쓰기 잠금의 범위를 확인한 것이며 실제 장애 빈도나 응답 시간을 측정한 값은 아니다. 수동 run도 계산이 쓰기 트랜잭션 안에 있고 state도 같은 잠금으로 시작한다. [재현 및 합격 조건](BLUEPRINT.md#lock-probe).

### 추가 관측 2 · AXI는 비교 결과를 먼저 본다

[고정 피드](https://github.com/hibi89/SMAX/blob/b4cf681b64acae1ff12dc698763f482418626017/index.json) 1~15회에서 AXNODE의 기록된 실행 시간 중앙값이 L1보다 큰 회차는 14개였다. 비교 단위는 회차이며 [집계 코드](../../../research/axi_report.py)의 두 필드를 비교했다. 입력은 AXI 2db2e91c1efa49322db804f47489ea89fb44343c의 공개 합성 실험이다. 순서 고정, 초기 설정 비용 제외, 환경 차이, 모델 미호출이 한계다. 이 수치로 토큰 절감이나 모델 성능을 주장할 수 없다. 다음 실험은 순서 교차와 초기화 비용을 포함한다. 기존 타이머나 결과 브랜치를 변경하지 않는다.

## 공개 직무에서 추출한 설계 질문

2026-12-28 조사. 공고는 역량을 비교하는 참고자료다. 마감·연봉·지원 적합도는 제품 수용조건에 넣지 않는다. 각 행의 SYS는 보조 설계 단위이며 제품 인수 번호를 대체하지 않는다.

|공고|실무에서 요구하는 능력|SMAX에서 보여 줄 증거|
|---|---|---|
|[코그니텀](https://www.jobkorea.co.kr/Recruit/GI_Read/50368335)|백엔드 설계, 검색·운영 환경, 장애 분석과 문서화|SYS-01/02/04 잠금 재현, 복구 전후 원장과 실행계획. Linux·Docker·OpenSearch 운영 경험은 별도|
|[메이드코프](https://www.wanted.co.kr/wd/404273)|인증·권한·API·배포 후 감시 및 복원|SYS-03/04/05 거절 사유, 정책 이전판 복구, 화면과 DB 대조. 실제 배포 승인과 분리|
|[맥킨리라이스](https://www.wanted.co.kr/wd/402678)|도구 호출과 작업 흐름, 비용·품질·속도 비교|SYS-05/07 실패 예시, 선택하지 않은 대안, 호출량과 단가 근거|
|[딥아이](https://www.wanted.co.kr/wd/383574) · [ITF](https://m.saramin.co.kr/job-search/view?rec_idx=55697862)|모델 실험·데이터 품질 및 LLM 응용|SYS-05 분리 데이터와 도구 호출 검증. 파인튜닝·검색 품질의 실측은 해당 모델과 자료가 있을 때만|
|[enechain](https://herp.careers/careers/companies/enechain/jobs/yIMtf_MtCTRe)|직원 신원, 허용 범위, 모델 게이트웨이, 예산, 감사|SYS-03/04/07 다른 직원 접근 거절, 비용 동시 예약, 검토 가능한 이력|
|[NVIDIA JR2025315](https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite/job/US-TX-Austin/Senior-Systems-Engineer----Agentic-AI_JR2025315)|에이전트 실행·조율·평가와 분산 처리|SYS-02/06 작업 소유권, 복구 및 팀 대조. 한 PC의 다중 프로세스로 분산 클러스터 경험을 주장하지 않음|
|[Recho](https://herp.careers/v1/recho/xnMhEqvhlKpo) · [Nuance Labs](https://job-boards.greenhouse.io/nuancelabs/jobs/4283935009)|추론 지연·처리량·메모리 측정, 배치와 최적화|SYS-07 측정 가능한 장치에서만 실제 모델 비교. 에뮬레이션으로 GPU 수치를 채우지 않음|
|[Indicium](https://job-boards.greenhouse.io/indiciumai/jobs/4519479101) · [Lightning AI](https://job-boards.greenhouse.io/lightningai/jobs/7733608003)|플랫폼 운영·진단·자동화와 장애 대응|SYS-04 포화, 지연, 원인 추적과 복구 절차. 실제 온콜·Kubernetes 운영 미검증|
|[Clariti](https://job-boards.greenhouse.io/clariticloudinc/jobs/8034469003)|평가와 보호 장치를 포함한 에이전트 운영|SYS-05 기존 규칙 대비 추가 가치, 중단 조건과 회귀 자료|

모든 기업의 기술을 한 제품에 설치할 필요는 없다. 현재 비교의 핵심은 실행과 판단을 추적하고 오류를 복원하는 능력이다. 모델 서빙 전문 역량은 별개로 검증한다.
