# SMAX² 운영진이 채택한 첫 설계 판본

[최신 목차](README.md) · [제안별 판단](DECISIONS.md) · [전체 로직도](OPERATIONS.md)

2026-12-28 · 설계 v1 · 공통 규격 `smax.square.handoff.v1`

아래 링크는 최초 합의한 문서를 가리킨다. 후속 변경 여부는 [담당별 최신판](README.md)과 비교한다. 기준은 [제품 설계 9e6d883](https://github.com/hibi89/SMAX/blob/9e6d88322dac40ca9a022aae48b1434e8a8b309f/docs/autonomy/SQUARE-DESIGN.md)에서 분기한 운영진 원본 [a11ba4b1](https://github.com/hibi89/SMAX/blob/a11ba4b12c3f15b0c0159181ba5f5e1c34ef8c7f/docs/square/OPERATIONS.md)이다. 각 담당 브랜치가 이 원본에서 갈라졌다. 설계 채택 기록은 실행 결과와 구별한다.

|담당|SMAX² 작업실|원본 프로젝트 상세 설계|
|---|---|---|
|에디슨|[de6e7ea2](https://github.com/hibi89/SMAX/blob/de6e7ea2cee8638652faa449e925f789a308ea9a/docs/square/TEAM.md)|[fa042c9b](https://github.com/hibi89/test-lab/blob/fa042c9bf44b58ed31946690c863a22dc7e5566f/docs/smax/DESIGN.md)|
|피터 빅셀|[e537670d](https://github.com/hibi89/SMAX/blob/e537670da8cfd0e6d398694e77f16b0239fe73b7/docs/square/TEAM.md)|[0e895939](https://github.com/hibi89/DECALCO-LOGICAL/blob/0e89593976c4abbdc010a4bb0cc20092ebbe30c1/docs/smax/DESIGN.md)|
|폰 노이만|[2ee66022](https://github.com/hibi89/SMAX/blob/2ee6602201533bd33dadb8296e295af3e5345616/docs/square/TEAM.md)|[bc070886](https://github.com/hibi89/AXI/blob/bc070886974bcbcb4c17c6f7efbd7c9120a4777b/docs/smax/DESIGN.md)|
|리처드 파인만|[4b5493c2](https://github.com/hibi89/SMAX/blob/4b5493c2b7bcdaae79469f55a4332fcdf8325b87/docs/square/TEAM.md)|권한이 있는 원본에서 대조|
|아카데미|[b0b7a3a7](https://github.com/hibi89/SMAX/blob/b0b7a3a7ba904043f345f83ba11e74927acc6d61/docs/square/TEAM.md)|권한이 있는 원본에서 대조|
|셜록 홈즈|[514ef0d8](https://github.com/hibi89/SMAX/blob/514ef0d81df68fcdc7997f5afe55ec054f30925a/docs/square/TEAM.md)|작업실에 검증 절차 수록|

## 판본을 바꿀 때

1. 담당자는 바뀐 가정과 반례, 원본의 전후 판본, 영향을 받는 사용처를 남긴다. 공개할 수 없는 자료는 원래의 권한 범위에서만 대조한다.
2. 짐머는 공통 계약의 필드·판정 의미·권한·복귀 조건이 달라졌는지 검토한다. 이전 기록을 다르게 해석하게 되면 새 규격 번호를 만든다. 기존 근거를 새 결과로 복사하지 않는다.
3. 셜록은 영향을 받은 경로만 새 입력으로 재현한다. 재현되지 않은 항목은 기존 판본에 남긴다. 회사별 도입과 철회는 각각 별도의 판단으로 기록한다.
4. 운영진은 다음 판본의 표를 추가하고 최신 목차를 갱신한다. 철회된 판본도 원인과 영향 조사에 필요하므로 최초 표는 유지한다.

## 최초 점검에 쓸 사례

[합성 인계서](example.json)에서 총액 30,000원이 그대로여도 품목이 P01에서 P02로 바뀌고 승인 근거가 없으면 보류해야 한다. 이 사례는 설명용이다. 결과를 이미 공개했으므로 독립 평가의 새 문제로 세지 않는다. 실제 실행과 별도 재현은 모두 `NOT_RUN`이다.

## v2 · 2026-12-28 · 자율 연구와 요청별 진단

[공통 운영 설계 6b7252ad](https://github.com/hibi89/SMAX/blob/6b7252ad6e5d7c80a962c7394d91f2fe3b6814cf/docs/square/OPERATIONS.md) · [협업 규칙](FELLOWSHIP.md) · [건의함](INBOX.md) · [진단 설계](DIAGNOSTICS.md)

이 판본은 개별 연구의 중앙 배정을 없애고, 제안·자료 공유·사본 검증을 서로 분리했다. 아래 판본은 공통 운영 설계와 동일한 협업 문서를 갖는다. 첫 판본의 적용 승인이나 검증 상태를 물려받지 않는다.

|참여자|SMAX² 작업실|공개 가능한 원본 설계|
|---|---|---|
|에디슨|[c3372a90](https://github.com/hibi89/SMAX/blob/c3372a907f2a419c0ac6acc7076ad5dc886f01ee/docs/square/TEAM.md)|[1ff770aa](https://github.com/hibi89/test-lab/blob/1ff770aa8bafc17d3a06fd4cee9217a1c87a1476/docs/smax/DESIGN.md)|
|피터 빅셀|[9aed7d11](https://github.com/hibi89/SMAX/blob/9aed7d11c8245620cd26a5f3e267acabcfcfa1b8/docs/square/TEAM.md)|[18cc9470](https://github.com/hibi89/DECALCO-LOGICAL/blob/18cc947001973c33d21a59393bfc1f3bf3a1a572/docs/smax/DESIGN.md)|
|폰 노이만|[65724945](https://github.com/hibi89/SMAX/blob/65724945d380f5cc107c369a5b245f90f18aa25f/docs/square/TEAM.md)|[6ebbf353](https://github.com/hibi89/AXI/blob/6ebbf353f4a1edb988a2d0872fe05ee4820e9690/docs/smax/DESIGN.md)|
|리처드 파인만|[07474d82](https://github.com/hibi89/SMAX/blob/07474d822cdb6e5c79965d82b1b77f4a7c153053/docs/square/TEAM.md)|권한 있는 원본에서 확인|
|아카데미|[90df4de7](https://github.com/hibi89/SMAX/blob/90df4de78bd6cb6a4b1ecdc09a5e5503d1d0f271/docs/square/TEAM.md)|권한 있는 원본에서 확인|
|셜록 홈즈|[3b362014](https://github.com/hibi89/SMAX/blob/3b3620148cbd8ee9e6236431f1bd855fecb64e66/docs/square/TEAM.md)|SMAX 작업실 기준|
|피카소|[786b951e](https://github.com/hibi89/SMAX/blob/786b951e106aeb72b1bed5711e6cb3c529aa6ec0/docs/square/TEAM.md)|SMAX 작업실 기준|
