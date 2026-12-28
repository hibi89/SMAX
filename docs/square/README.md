# SMAX² 운영진 설계실 · v2

[한스 짐머의 개발 과제 6개와 주말 재개 기준](ZIMMER.md) · 첫 과제는 자율 연구 연결이다.

[자율 연구와 동료 협업](FELLOWSHIP.md) · [새 건의와 피드백](INBOX.md) · [공동 건의함](https://github.com/hibi89/SMAX/issues) · [관제와 진단](DIAGNOSTICS.md)

각자 연구하고 싶은 질문부터 고른다. 공유할 발견은 원본과 이용 조건을 연결한다. 동료가 바로 이어서 시험할 수 있고, 조직 차원의 결정이 필요한 경우에만 운영진과 상의한다.

[최초 채택한 판본과 갱신 절차](BASELINE.md) · 아래 작업실 링크는 각 브랜치의 최신 문서다.

월트형과 한스 짐머가 함께 결정할 때 보는 지도다. 브랜치 이름은 문서의 용도를 나타낸다. 이 저장소는 공개 상태이므로 개인 메모·실제 승인 정보와 비공개 연구 자료는 각자의 허용된 공간에 남긴다.

1. [전체 로직과 책임자](OPERATIONS.md)에서 업무 운영 → 연구 → 검증 → 회사별 적용 → 결함 회수 경로를 본다.
2. [건의 4건의 판단과 적용 순서](DECISIONS.md)에서 채택한 부분, 미룬 부분과 필요한 근거를 찾는다.
3. [공통 기록 계약](CONTRACT.md)과 [합성 인계 예시](example.json)를 같은 판본으로 사용한다.
4. [기존 화면 시안](../autonomy/square-preview.html)은 로컬에서 열어 본다. 개발 기능의 증거는 [별도 결과](../autonomy/systems/PORTFOLIO.md)에서 확인한다.

## 누가 어느 브랜치를 읽나

|작업실|첫 질문|산출물과 인계|
|---|---|---|
|[에디슨](https://github.com/hibi89/SMAX/blob/team/edison/docs/square/TEAM.md)|이미 더 단순한 방법이 있는가?|원본과 비교 조건 → 피터·셜록|
|[피터 빅셀](https://github.com/hibi89/SMAX/blob/team/peter/docs/square/TEAM.md)|어느 조합이 실제 차이를 만들었나?|제거 실험과 반례 → 원 연구자·셜록|
|[폰 노이만](https://github.com/hibi89/SMAX/blob/team/von-neumann/docs/square/TEAM.md)|이번 입력에서 과거 경험을 다시 써도 되는가?|동등성·철회 결과 → 검증소|
|[파인만](https://github.com/hibi89/SMAX/blob/team/feynman/docs/square/TEAM.md)|계산을 생략해도 원하는 결과가 남는가?|적용 조건과 준비·읽기 비용 → 피터·폰 노이만|
|[피카소](https://github.com/hibi89/SMAX/blob/team/picasso/docs/square/TEAM.md)|두 요청은 어떤 결과로 이어졌고 무엇을 모르는가?|관측 근거와 누락 → 사용자·검증소|
|[셜록 홈즈](https://github.com/hibi89/SMAX/blob/team/sherlock/docs/square/TEAM.md)|원 연구자의 도움 없이 재현되나?|검증 범위와 차단 사유 → 짐머|
|[아카데미](https://github.com/hibi89/SMAX/blob/team/academy/docs/square/TEAM.md)|다른 회사에서도 근거를 설명할 수 있는가?|공개 실습과 반례 → 짐머·담당자|

담당 브랜치에는 공동 경계와 전달 형식을 둔다. 상세 실험 설계는 각 원본 프로젝트의 `design/smax-square` 브랜치에서 `docs/smax/DESIGN.md`를 확인한다. 공개가 허용된 프로젝트만 여기서 직접 연결한다. 독립 검증은 셜록, 요청 진단은 피카소의 SMAX 브랜치에서 확인한다. 원본 소유자가 아닌 프로젝트에서 기술을 대신 승인할 수 없다.

- [에디슨의 기준 비교](https://github.com/hibi89/test-lab/blob/design/smax-square/docs/smax/DESIGN.md)
- [피터의 조합 시험](https://github.com/hibi89/DECALCO-LOGICAL/blob/design/smax-square/docs/smax/DESIGN.md)
- [폰 노이만의 경험 재사용](https://github.com/hibi89/AXI/blob/design/smax-square/docs/smax/DESIGN.md)

## 다시 시작할 때

운영진 정본은 `ops/square`, 설계 인터페이스는 `team/*`, 제품 구현은 `dev/smax-l4-l5`에 둔다. 역할 브랜치의 공통 문서는 분기 당시 사본이다. 변경 시 기준 커밋과 계약 판본을 대조해 영향을 받는 담당 문서만 갱신한다. 읽음, 문서 작성, 독립 검수, 제품 반영과 출시를 별개로 기록한다. 충돌이 생기면 새 판본이 확인될 때까지 이전 유효 결정을 유지한다.
