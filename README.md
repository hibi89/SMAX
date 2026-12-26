> **이 브랜치에서 진행할 일 · SMAX² 자율업무판 · 2026-12-26 KST**  
> [코덱스 시작점](CODEX_START.md) · [제품](docs/autonomy/PRODUCT.md) · [메뉴](docs/autonomy/SCREENS.md) · [실행](docs/autonomy/ENGINE.md) · [Cloudflare](docs/autonomy/CLOUDFLARE.md) · [개발 큐](docs/autonomy/BUILD.md) · [시험](docs/autonomy/ACCEPTANCE.md)
> 사장님이 목표와 권한을 정하고 AI 직원이 반복 업무를 추적합니다. 사람은 근거가 있는 예외와 정책 변경만 결정합니다. L4 정산 검토와 L5 문의 분류 개선 연구를 위한 설계입니다. 실제 자율 운영은 검증 전입니다.
> 분기 기준 a562e44de222b9de126b0b5da5e5ad9c02e913a2 · 아래는 기존 문서와 운영 이력입니다.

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
