# 검증실 · 수치 확인과 재현

2026-12-28 06:11 KST · 28d54c9e906f2033fa73849682cc03375d835c02 · SYS-04/07 · SQ-05/09/14/17 (R05/09/14/17) · A14/22/24/37/44 보조 증거

## 검토 절차

Windows 11, Python 3.11.9, SQLite 3.45.1, Edge 159.0.4402.78. 인터넷 차단 브라우저에서 합성 시험의 수치만 열었다. 별도 실행기, 폰트, 외부 링크나 모델 호출은 필요하지 않다. 입력은 `docs/autonomy/systems/evidence/raw-digests.json`으로 고정한 파일 29개다. 새 측정을 수행하려면 각 기능의 원래 명령을 사용한다.

저장소 루트에서 새 경로에 실행한다.

```powershell
python -I -S -B -X utf8 research/evidence_report.py review.html
python -I -S -B -X utf8 research/evidence_report.py review.html --verify
python -B -X utf8 research/check_report_ui.py review-ui
Push-Location research
python -B -m unittest -v test_research test_model_trial test_device_trial test_intent_trial test_check_systems test_evidence_report
Pop-Location
```

생성과 바이트 확인은 표준 라이브러리만 사용한다. 화면 확인은 기존 Playwright와 Edge가 필요하다. `review-ui`도 새 폴더여야 한다.

## 관측

- PASS · 재계산한 숫자의 분기와 표시값이 일치한다. 측정 판본 3종 × 예약·수동 × 중앙값·p95, 직원 수 4종 × 슬롯 3종, 회귀·별도 자료 2종을 너비 360·1366에서 모두 조작했다.
- PASS · 너비 180·320·360·390·768·1366·1920 CSS px에서 메뉴 6개씩 총 42회, 접힌 설명을 연 뒤까지 넘침·버튼 간 겹침·미정 숫자를 확인했다. 키보드 선택 및 설명 열기 29회. 다른 요청 0건, 브라우저 오류 0건. CSS 너비를 바꾼 시험이다. Studio 자체의 실제 200% 확대는 별도 기록했다.
- PASS · 연구 회귀 32건 중 검증실 5건. 입력 실패 시 미생성, 기존 경로 덮어쓰기 거부, 1바이트 변경·추가·절단 검출. 본문 스크립트의 지문과 출력 바이트를 비교했다. 검증 명령은 현재 신뢰하는 소스 트리와의 일치 여부를 확인한다.
- HTML 59359 bytes · SHA-256 `c890c5e4296fc037b866fc30435bd2f8df493d59c5ebee7dd374cfa43f3a8b5a`. 문제 발생 시 기존 파일은 그대로 두고 검증한 코드와 입력에서 새 이름으로 다시 만든다. 결과 화면은 해당 판본의 관측값만 보여 준다.
- 별도 PC, 실고객, 외부 배포 및 제3자 블라인드 검수 NOT_RUN. 실제 수용 시험과의 관계는 개별 판본 기록을 참조한다.
