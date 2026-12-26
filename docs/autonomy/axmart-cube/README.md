# AXMART³ 설계 자료 · SMAX² 개발 브랜치

[AXMART³ 전체 설계도](docs/AUTONOMY_BLUEPRINT.md) · [현행 요구사항](REQUIREMENTS.md) · [공급자 개발 작업과 인수 사례](CODEX_START.md)

2026-12-26 KST에 확인한 [hibi89/AX_MART 원본](https://github.com/hibi89/AX_MART/blob/fc821d8add8987113a0382734527cb9d6cf14c17/docs/AUTONOMY_BLUEPRINT.md)을 기준으로 한다. 기준 커밋은 `fc821d8add8987113a0382734527cb9d6cf14c17`이다. 전체 설계도는 원문 그대로이며 인수 자료와 요구사항은 현재 통합에 필요한 부분을 발췌했다.

| 확인할 사항 | 이 브랜치의 기준 문서 |
|---|---|
| 등록·검증·부품·회수·유통·과금 가설 | [AXMART³ 전체 설계도](docs/AUTONOMY_BLUEPRINT.md) 1~9절 |
| 회사 안에서의 탐색·채택·재검증과 권한 | [내장 마켓 계약](../MARKET.md) |
| 009 후보의 입력값과 금지 행동 | [합성 카탈로그](../examples/catalog.json)와 설계도 6절 |
| 개발 순서와 담당 범위 | [SMAX² 개발 인계](../../../CODEX_START.md)와 [개발 큐](../BUILD.md) |

SMAX²의 제품 범위와 화면은 [통합 설계](../PRODUCT.md)를 우선한다. 기존 공개 사이트는 미리보기이며, SMAX² 안에서 탐색과 위임을 마치도록 한다. 외부 등록·결제·실제 배포는 별도 승인 대상이다.

이 사본은 자동 동기화되지 않는다. 원본 변경 시 기준 커밋, 본문, AM 작업 목록, 009 명세와 검증 기준의 차이를 확인한다. 내장 계약과 인수시험에 미치는 영향을 함께 검토하고 원문·출처·예시를 한 커밋에서 갱신한다.
