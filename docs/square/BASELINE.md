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
