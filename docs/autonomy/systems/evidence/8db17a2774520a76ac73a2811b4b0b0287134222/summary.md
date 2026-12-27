# SQ-10~11 · 채택과 공급 중단

2026-12-28 03:46 KST · R10~11 · A25~30 · 기능 `8db17a2774520a76ac73a2811b4b0b0287134222`
Windows 11 / CPython 3.11.9 / SQLite 3.45.1 / Edge 159.0.4402.78. catalog.json의 009와 시험에만 쓴 lab.settlement@1을 분리한다.

```powershell
cd autonomy
python -B -m unittest -v test_market test_bundle test_bora
python -B check_studio_ui.py "$env:TEMP/market-evidence"
```

|확인한 위험|관측|회귀 경로|
|---|---|---|
|009가 실무 위임으로 변함|6개 사례 재생 후 미부여. 유료 실행 0건|test_preview_only_009|
|오류 목록으로 바뀜|중복·미상 권한·잘못된 형식·연결 실패 거부, 이전 유효본 보전|test_invalid_refresh_preserves_last_valid|
|동일 배정과 다른 회사 재사용|같은 위임과 예약 1건, 다른 사업장의 재사용 거부|test_scope_unique_booking_and_workspace|
|부품 철회·버전 경합|실행 중 확정과 옛 승인 거부, 유효성 재검사|test_withdraw_blocks_running_job_and_dependency, test_update_and_local_change_invalidate_approval|
|예산 근거 부족·기한 경과|비용·시간 미확인과 순환 의존성 차단. 복귀점이 없으면 사건 1개|test_unknown_cost_or_duration_and_dependency, test_offline_pin_expires_and_no_invalid_fallback|

Python 관련 시험 20/20 PASS, 종료 0. Edge에서 6개 메뉴 및 마켓 4탭, 뒤로 가기, 후보 검증과 유료 조건 거부를 확인했다. [7개 메뉴로 다시 확인](../8efc19a6d45e594c7939b6b90d9391269fcee98b/summary.md). 실제 공급자 등록·외부 계정 인증·과금·독립 검수 NOT_RUN. 재개할 때는 유효한 의존성으로 다시 시험해 명시적으로 승인한다.
