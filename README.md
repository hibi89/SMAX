> **SMAX² · 자율 연구 v2** · [공동 연구](docs/square/FELLOWSHIP.md) · [건의하기](docs/square/INBOX.md) · [전체 로직도](docs/square/OPERATIONS.md) · [관제와 진단](docs/square/DIAGNOSTICS.md) · [작업실](docs/square/README.md)

> **1.1 무인 수신** · `python -I -B -X utf8 autonomy/order_agent.py --watch` · [전체 예외·변경분·복구](docs/autonomy/orders/README.md)
> **주문 검산 1.1 · 로컬 실행**　[사용법과 AI 호출](docs/autonomy/orders/README.md) · [연구 방향](docs/autonomy/orders/DIRECTION.md) · [검증 기록](docs/autonomy/orders/VERIFY.md)
> 합성 실습은 `autonomy/Order-Demo.cmd`, 실제 자동 수신은 `autonomy/SMAX.cmd`에서 시작합니다. 검산 결과는 이 PC에만 남습니다.

> **SMAX² 통합판 · 2026-12-26 KST · dev/smax-l4-l5**  
> [시작](CODEX_START.md) · [통합 설계](docs/autonomy/PRODUCT.md) · [화면](docs/autonomy/SCREENS.md) · [내장 마켓](docs/autonomy/MARKET.md) · [업무와 팀 실험](docs/autonomy/WORK.md) · [실행](docs/autonomy/ENGINE.md) · [Cloudflare](docs/autonomy/CLOUDFLARE.md) · [큐](docs/autonomy/BUILD.md) · [시험](docs/autonomy/ACCEPTANCE.md)  
> SMAX²에서 사장님은 일을 맡기고 아침에 필요한 결정만 확인합니다. AXMART³는 내부 메뉴입니다. [통합 최종설계도](docs/autonomy/PRODUCT.md)에서 일곱 메뉴, 아홉 직원 역할, 세 가지 업종별 활용법을 확인하세요. 현재는 개발 설계 단계이며 아래 교육판은 이전 버전입니다.  
> [AXMART³ 전체 설계도](docs/autonomy/axmart-cube/docs/AUTONOMY_BLUEPRINT.md) · [공급자 요구와 인수 자료](docs/autonomy/axmart-cube/README.md)  
> 기본 AI 직원 채용·직접 제작·팀 구성·로컬 실행은 무료로 설계합니다. 연구는 합성 자료를 사용하며 실제 업무 자료를 자동 수집하지 않습니다.  
> 분기 기준 a562e44de222b9de126b0b5da5e5ad9c02e913a2 · 개편 직전 5db9a71c6279702c9899963a02aeb6394c5317e6 · 아래는 기존 운영 이력이다.

---

> **최신 사용자 고정 역할 — 스총(2026-10-25):** 사용자 문구 **`너는 스총이다 레포지토리보고 작업이어가셈`**은 `hibi89/SMAX` 전담 총괄을 지정한다. 과거 이 문서에서 assistant를 '해커톤 총괄 겸 SMAX 총괄'로 쓰던 부분은 **폐기된 역사 기록**. 최신 정본 [CHAT_BOOTSTRAP.md](CHAT_BOOTSTRAP.md) → [스총 완전한 인수인계](docs/STECHONG_CANONICAL_CONTEXT_20261025.md). `ㄱ`은 실제 승인된 다음 SMAX 안전 작업만. 과거 사용자 지시·실행 증거와 충돌 시 최신 HEAD/결정 우선.

# SMAX — Self-Made AX Platform

> **PRIVATE commercial project · planning start 2026-10-25 KST · not launched**

SMAX is a self-service **AX standardization and automation platform**. A business supplies process explanations and permitted sample files; an AI component proposes a **standardized** workflow; deterministic validation and explicit human approval precede any execution. Businesses adapt to supported SMAX workflows. SMAX is **not** a bespoke agency that promises to reproduce every legacy process.

## Read first (new chats and Codex)

1. [CHAT_BOOTSTRAP.md](CHAT_BOOTSTRAP.md) — single-message resumption
2. [HANDOFF.md](HANDOFF.md) — exact next steps and approval boundaries
3. [docs/PRODUCT_STRATEGY.md](docs/PRODUCT_STRATEGY.md) — agreed concept
4. [docs/BUSINESS_MODEL.md](docs/BUSINESS_MODEL.md) — price hypotheses, audiences, distribution and resale
5. [docs/COSTS_AND_GATES.md](docs/COSTS_AND_GATES.md) — zero-cost-first financial controls
6. [docs/ROADMAP.md](docs/ROADMAP.md) — phased 14-day technical prototype plan
7. [docs/DECISION_LOG_20261025.md](docs/DECISION_LOG_20261025.md) — decisions, unknowns, rejected directions
8. [STATUS.md](STATUS.md) — verified versus planned

## Rules

- Private GitHub source. Publish only intentionally sanitized marketing/demo material.
- **Never** commit secrets, personal information, client files, API keys, or live credentials.
- No payment, public deployment, third-party transmission of real company data, or paid API without explicit owner approval.
- Product is **not built/sold yet**. Price, timing, valuations and market-size claims are hypotheses until tested.
- This is **separate from KIC, PayPal and UGREEN hackathons**. Those repos/deadlines must not be modified by SMAX tasks.
- Owner final decision maker; assistant acts as integrated hackathon supervisor and SMAX planning/development lead.

## SMAX² × IL LABS VOICE

[연구개발센터](https://smax-square.pages.dev/research)에서 상황 6종과 AI 합성음 2종을 비교하고 GitHub 공개 이슈로 의견을 남길 수 있습니다. 회사 자료와 개인정보는 올리지 마세요. [운영 및 분리 배포 안내](cloud/README.md#voice-025)를 확인하세요.

### SMAX² 연구 브리핑 026
[공개 브리핑](https://smax-square.pages.dev/lab) · [PC 출근 및 심의 연동 안내](research/README.md)
Windows에서는 research/SMAX-Brief.cmd를 실행해 PC 전용 요약을 갱신합니다.
