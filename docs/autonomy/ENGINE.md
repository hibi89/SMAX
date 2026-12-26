# 실행 구조와 데이터 계약

[시작점](../../CODEX_START.md) · [비용·운영](CLOUDFLARE.md) · [시험](ACCEPTANCE.md)

## 실행 경계

첫 구현 제안은 Windows 11, Python 3.11 표준 라이브러리, SQLite, 로컬 UI다. 기존 JS 코어를 재사용할 때는 Node 기반 단일 실행기로 대체해도 된다. 한 업무의 계산 정본은 하나만 둔다. 첫 합성 사례는 GPU·LLM·유료 API·가상화 없이 오프라인에서 재현한다. 화면은 정적 HTML 또는 React/TypeScript 중 기존 자산과 테스트 비용으로 선택한다.

- Cloudflare 공개 가능 영역에는 예시와 설명만 둔다. 실제 업무 화면은 로컬 실행기가 같은 출처로 제공한다. 웹에서 임의로 PC 폴더를 읽을 수 있다고 가정하지 않는다.
- 실행기는 지정한 폴더와 출처만 읽는다. 테스트용 임시 디렉터리에서 시작하고 외부 파일·심볼릭 링크 경유·허용 경로 이탈은 거부한다. 수신 중인 파일은 완료 표식과 목록을 확인한 뒤 읽는다. 원본은 읽기 전용이다.
- 로컬 API는 루프백에만 열고 허용 Host·Origin, 세션, CSRF, 사업장·역할별 권한을 서버에서 검사한다. 외부 페이지의 직접 호출을 허용하지 않는다. 브라우저에 서비스 비밀을 넣지 않는다. 네트워크 연동이 필요한 향후 버전은 별도 승인과 분리 시험 후 검토한다.

## 최소 저장 계약

| 객체 | 필수 필드와 의미 |
|---|---|
| Delegation | workspace, employee, workflow, allowed_actions, sources, policy_version, schedule, deadline, reviewer, state, approved_at |
| Batch | workspace, source, period, revision, completeness, received_at, digest, row_count, source_lineage |
| Run | run_id, delegation_id, batch_set, policy_version, dedup_key, state, attempt, next_check_at, lease_until, started_at, ended_at |
| Case | case_id, workspace, order_id, line_id, reason, latest_revision, evidence_refs, amount_krw, state, owner, due_at |
| Decision | decision_id, case_or_proposal, expected_revision, action, actor, reason, decided_at, request_id |
| Artifact | run_id, scope, report_version, local_path_ref, digest, verification, omitted_sources |
| Proposal | proposal_id, observation_window, baseline, candidate, train_set_ref, holdout_ref, metrics, vetoes, approval, previous_version, status |
| Event | event_id, entity, revision, occurred_at, actor, event_type, prior_state, next_state, reason, evidence_refs |

모든 키를 사업장 범위로 조회한다. UTC로 저장하고 화면의 KST 업무일, 마감·휴일 규칙 버전을 별도로 둔다. 같은 기준일의 새 누적 원장은 이전 스냅샷을 대체하되 이력을 보존한다. 서로 다른 회차를 임의로 결합하지 않는다. 원본 식별자가 불안정하면 후보로 남기고 자동 연결하지 않는다.

## 한 회차가 끝나기까지

1. 실행 시각에 권한·정지·기한을 확인한다. 승인된 위임과 스냅샷 묶음, 업무일, 정책 버전을 합친 키로 중복 실행을 막는다. 동시에 실행기가 둘이면 DB 고유 제약과 임대 만료를 이용해 한 개만 처리한다.
2. 원장이 없으면 WAITING_SOURCE, 완전한 원장의 유효행 0개는 EMPTY, 파싱 불능은 INVALID, 작업기 오류는 FAILED다. 입력이 불완전한 회차의 차액은 null이다. 공급자 목록이 없으면 파일 안의 대조만 확인했다고 적는다.
3. 모의 기본값은 30분 간격, 최초 수신 확인 후 재시도 최대 3회, 마감 11시 KST다. 둘 중 먼저 닿은 시점에 해당 원인별로 한 번만 보고한다. 시험에는 가상 시계를 사용한다. 권한·형식 오류는 자동 반복하지 않는다. 뒤늦은 새 자료는 별도 회차로 연결한다.
4. 원장 대조 → 독립 계산 비교 → 사건 변경 → 검토본 임시 작성 → 재개봉·개수·합계·근거 확인 → 원자적 교체 → 완료 순서로 진행한다. DB와 파일 사이에서 꺼졌을 때 미완료 기록과 파일 지문으로 재조정한다. 불일치하면 격리하고 성공 영수증을 발행하지 않는다.
5. 결정에 사용한 자료 버전이 달라지면 이전 승인 요청을 거부하고 현재 차이를 보여 준다. 업무 정지 및 권한 회수는 실행 직전과 산출물 확정 직전에 재검사한다. 일시정지 중 새 배정은 하지 않는다. 결정함·실행·사건 상태는 별개다.

## L4 · 정산 검토 명세

합성 예시는 단일 사업장, KRW 공급가, 개 단위, 발주행별 단일 품목이다. 정수 원·정수 수량만 계산한다. 외화·부가세·소수 단위 환산은 별도 계약 전까지 보류한다. 각 파일의 문서 ID, 발주 및 행 ID, 품목, 단위, 수량, 단가, 정정 대상 ID를 보존한다. 반품은 원입고를 참조하고 감액은 원청구를 참조한다. 음수 두 번 적용, 원전표 초과, 타 행 상계, 동일 ID의 다른 내용은 자동 해소 금지다.

- 순입고 = 유효 입고 합 − 연결된 반품 합. 청구 공급가 = 원청구 합 − 연결된 감액 합. 차액 = 청구 공급가 − 순입고 × 승인 단가. 순입고가 발주보다 적으면 잔량 표시와 과청구 여부를 나눈다.
- 같은 차액 0원이어도 증빙 추가, 청구 수정, 반품 삭제, 타 발주로 입고 이동을 분리한다. 이전 행과 달라진 근거·수량·존재 여부를 먼저 검사한다. 출처나 단위가 다르면 금액 비교보다 보류가 우선이다.
- 결과물은 회계 검토본, 미결 목록, 행별 근거표, 실행 영수증이다. 보고서에는 자료 기준 시각과 미확인 사실을 함께 기록한다. 내보낸 표에서 수식으로 해석될 수 있는 외부 문자열은 무해하게 처리한다. 로그에는 전체 원장 행을 남기지 않는다.

## L5 · 고객 문의 분류 개선

이전 처리 기록에서 반복 확인된 패턴을 모은다. 최초 후보는 10분 이내 같은 사업장·고객·주문·본문인 일반 문의를 기존 건에 연결하는 것이다. 고객 또는 주문 식별자 누락, 첨부 변경, 내용 변경, 환불·취소·불만, 시간 역전은 사람이 본다. 원문을 삭제하거나 자동 회신하지 않는다.

1. 관찰 기록에서 반복 횟수, 검토 시간과 잘못 묶인 사례를 집계한다. 후보가 유리하지 않으면 제안하지 않는다. 동료가 직접 설정한 기준, 자동 발견, 데모 고정 제안을 구별한다.
2. 허용된 규칙 필드만 바꾼 후보를 만든다. 제안 생성에 쓴 고객·주문 묶음과 평가 묶음을 분리하고, 평가용 정답은 후보 생성기에 제공하지 않는다. 현행·후보를 같은 입력으로 읽기 전용 재생한다.
3. 합성 시험에서 위험 문의 누락, 다른 고객 합침, 원문 손실이 단 한 건이라도 있으면 기각한다. 추가로 개별 검토 감소와 총 처리 비용을 비교한다. 표본 부족은 근거 부족이다. 예시 18건은 동작 설명용이고 일반화 근거가 아니다.
4. 제안서에 정책 차이·표본·오류·예상 절감·복원점을 넣는다. 승인 시 현재 정책 버전과 비교하고 승인된 역할·범위에만 새 버전을 적용한다. 기존 결정과 원문은 소급 수정하지 않는다.
5. 다음 회차에 분류 결과를 다시 측정한다. 위험 누락 신호가 생기면 즉시 비활성화하고 이전 승인 버전으로 복원한다. 영향을 받은 사건을 다시 열고 근거를 기록한다. 관찰→후보→분리 시험→승인→적용→사후 검증→복원이 여러 회차에서 확인돼야 지속 개선 연구 결과를 논할 수 있다.

## 화면에서 호출할 로컬 API 초안

| 요청 | 응답과 실패 조건 |
|---|---|
| GET /api/overview?day=YYYY-MM-DD | snapshot_id, as_of, last_success, counts, pending_decisions, worker_health |
| GET /api/runs/{id} 또는 /api/cases/{id} | 이벤트 시간선·원본 참조·검산·다음 확인 시각. 권한 밖 원본 경로와 값은 제외 |
| POST /api/decisions | 대상 ID, expected_revision, request_id, action, reason. 허용된 동작만 실행. 중복 요청은 같은 결과, 버전 충돌은 409 |
| POST /api/delegations/{id}/simulate 또는 /activate | 제한된 업무 정의를 검증. 시뮬레이션 성공과 승인 버전이 맞을 때만 배정 |
| POST /api/proposals/{id}/evaluate, /approve, /reject, /rollback | 비교 결과와 버전 이력. 시험 미완료, 폐기된 정책, 권한 없음은 적용 실패 |
| GET /api/reports/{id} | 검증된 결과물만 제공. 임의 파일 경로 입력은 받지 않음 |

입력 오류는 422, 권한 부족은 403, 일시 장애는 503과 다음 확인 시각으로 표현한다. 저장·재시도·재개가 필요한 명령에는 요청 ID를 요구한다. 동일 ID로 본문이 바뀌면 충돌 처리한다.

## 통합판의 추가 객체

사업장·실습·연구·운영 공간을 키에서 구별한다. 운영 레코드와 합성 레코드는 저장 영역도 분리한다. 상품 카탈로그의 공개 필드 외에는 모든 조회가 현재 사용자와 사업장의 권한 검사를 통과해야 한다.

| 객체 | 주요 필드 | 일관성 규칙 |
|---|---|---|
| CatalogSnapshot / ItemVersion | snapshot_id, source_revision, item_id, version, artifact_digest, policy_version, environment, release, channels, dependencies, evidence_refs, valid_until, revocation_check_due | 버전 미상은 후보로만 보존한다. 실행 가능 버전은 덮어쓰지 않는다 |
| Adoption | workspace, employee, item_version_ref, scope_digest, simulation_ref, approver, delegation_id, previous_id, status | 회사·직원·업무·동일 범위의 활성 위임은 하나. 채택만으로 예약을 만들지 않는다 |
| DayClose | workspace, day, snapshot_id, revision, run_refs, case_refs, missing_sources, carried_case_ids, prior_close | 최초 마감 보존, 정정은 후속 판. 재시작·새로고침이 이월을 복제하지 않는다 |
| PracticeAttempt | sandbox, lesson, input_revision, answer, reasons, feedback, try_index | 정답 공개 전 답변 기록. 운영 공간으로 복사 가능한 값은 재검사할 위임 양식뿐이다 |
| Goal / Plan | sandbox, goal_id, revision, objective, constraints, deadline, replan_limit, prior_plan, evidence, status | 합성 전용. 상위 예산, 허용 행동과 마감은 하위 계획이 바꾸지 못한다 |
| Task / Handoff | plan_id, task_id, depends_on, employee_ref, scope, input_refs, output_ref, verifier, state, reason, revision | 순환과 권한 초과를 거부하고 같은 입력의 중복 인계를 막는다 |

## 추가 로컬 API 초안

| 요청 | 계약 |
|---|---|
| GET /api/market/items 및 /api/market/items/{id}/evidence | 공개 가능 범위만 반환한다. 후보의 미측정값은 null이며 금지된 동작은 사유와 함께 표시한다 |
| POST /api/adoptions 및 /api/adoptions/{id}/simulate | 회사와 버전을 고정해 초안과 격리 시험 영수증을 만든다. 미출시 항목은 체험 전용이다 |
| POST /api/adoptions/{id}/request-approval | 심사 가능한 명세만 결정함으로 연결한다. 승인 뒤 기존 delegations의 activate를 재사용해 이중 스케줄을 막는다 |
| GET /api/briefing 및 /api/reports/weekly | 업무일과 snapshot_id, 누락, 분모, 기준 기간을 반환한다. 승인 대기와 미완료 업무를 따로 집계한다 |
| POST /api/closings | 기준일·스냅샷·이전 판을 확인하고 원자적으로 마감한다. 같은 요청은 같은 영수증을 반환한다 |
| POST /api/practice/attempts | 합성 사례만 수용한다. 운영 연결 정보 입력과 운영 원장 참조는 거부한다 |
| POST /api/research/plans 및 /api/research/plans/{id}/replay | 실험 설정을 켠 합성 공간에서만 작동한다. 실제 외부 도구, 직원 채용, 원격 변경은 호출할 수 없다 |

변경에는 request_id와 기존 대상의 expected_revision을 요구한다. 같은 키·다른 내용과 오래된 승인에는 409를 반환한다. 요청 본문이 지정한 사업장을 그대로 신뢰하지 않는다. 거래·연락·원본 쓰기·권한 확대는 이 경로에서 차단한다.

### 팀 실행과 복구

1. 목표를 승인 범위가 있는 하위 작업으로 나눈다. 계획은 유한한 비순환 그래프다. 읽기 범위와 결과 검증자를 고정한다. 계획 추천자가 새 권한을 부여하거나 자체 승인할 수 없다.
2. 판다의 재고 요약 뒤 루키의 수량 초안과 관련 부서 검토가 가능해진다. 모아는 수량 근거와 금액을 별도 계산한다. 금액 충돌, 역할 누락, 검산 실패 시 해당 경로의 결과 확정을 중지한다.
3. 사업장·목표·판·작업·입력 묶음으로 실행을 중복 제거한다. 원본이 바뀌면 관련 하위 결과와 그에 의존한 결정만 무효화한다. 다른 경로의 결과는 입력과 정책이 일치할 때만 참조한다.
4. 팀 전체 예산은 같은 시점의 대안 중 선택된 안에 대해서만 합산한다. 동시에 만든 여러 초안의 합이 한도를 넘으면 어느 하나도 확정하지 않는다. 주문 예산과 실행 비용은 따로 기록한다.
5. 정지나 재시작 시 마지막 검증된 지점에서 이어간다. 계획 한도·기한·추가 권한 요구가 발생하면 요약과 미해결 조건을 한 번만 남긴다. 목표 결과, 사건 결과, 개별 작업 결과를 합산해 건수를 부풀리지 않는다.
