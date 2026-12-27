# SQ-09 · 실행본과 정적 예시의 경계

2026-12-28 03:43 KST · R09 · A22~24 · 기능 `b9ac27eaae92b6d91dc90b842f7298f364abf461`
Windows 11 / CPython 3.11.9 / SQLite 3.45.1 / Edge 159.0.4402.78. 합성 원장은 기존 input.json, 목록은 catalog.json을 줄바꿈 정규화 후 고정 지문과 대조했다. 관찰자는 개발자와 자동 시험이다.

```powershell
cd autonomy
python -B -m unittest -v test_bundle
python -B bundle.py "$env:TEMP/new-square-build"
python -B check_ui.py "$env:TEMP/new-square-build/example/index.html"
```

- 로컬 PASS 4/4, 명령별 종료 0. 두 번 만든 ZIP의 파일명·순서·지문이 같다. 한국어와 공백을 포함한 새 폴더에서 격리된 Python 자식이 번들만 불러 처음부터 빈 가상 회사 조회에 성공했다. [결과 크기와 지문](metrics.jsonl).
- 예시는 index.html 한 개, 34,179바이트다. 1440·390·320px에서 기존 정적 시연 시험을 통과했다. 시험 도구가 만드는 스크린샷은 배포 파일에서 제외한다. CSP와 허용 목록으로 외부 요청, 실제 회사 DB와 실행기 혼입을 차단한다. 로컬 빌드 한도 512 KiB / 4 MiB이며 공급자 요금제의 수치를 의미하지 않는다. 예시 한도 200바이트로 축소하거나 지문을 바꾸면 빌드가 실패하고 기존 검토본 120,000원이 다시 열린다. 클라우드 동기화는 비활성, 실제 전송 한도 시험 NOT_RUN.
- 같은 PC의 새 경로에서 스냅샷을 복원해 이전 검토본, 사건 순서와 금액, 이월 여부를 대조했다. 활성 승인과 예약은 자동 승계하지 않는다. 원본에는 권한과 예약이 남아 있다. 백업에 한 바이트를 덧붙이면 새 폴더를 실행 가능 상태로 만들지 않는다. 훼손 시 사본 격리 후 검증된 백업으로 다시 시작한다.
- A23의 **다른 Windows PC**는 확보하지 못해 NOT_RUN. A22 대화형 확대·키보드는 [SQ-14에서 재검사](../8efc19a6d45e594c7939b6b90d9391269fcee98b/summary.md)했다. 별도 검수, 실제 장치 이전과 운영 배포도 NOT_RUN.
