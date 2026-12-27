# 네 번째 측정과 재시작을 포함한 검증실

2026-12-28 06:29 KST · `33d3525f7ed3f921a3c8c4085dba250fd9197da2` · SYS-04/07 · SQ-03/05/09/14/17 (R03/05/09/14/17) · A09/14/22/37/44 보조

Windows 11, Python 3.11.9, SQLite 3.45.1, Node 24.22.3. 저장소 루트에서 `python -I -S -B -X utf8 research/check_systems.py`로 34개 파일을 직접 대조한다. [4차 잠금 비교](../70095e219f752ee42438042029f0421ad63aac8d/summary.md)와 실제 60초 만료, 중단된 요청의 응답과 재전송, 위임 증빙 변경을 묶었다. 이전 29개 파일의 지문은 보존했다. 해당 판본의 [4개 그룹 실행 기록](suite.json)을 따른다. 합성 회귀 198 + 34 + 28 + 6 = 266 PASS.

`python -B -X utf8 research/check_report_ui.py 새폴더`는 Edge로 7개 너비와 6개 메뉴의 42가지 조합, 두 너비에서 시간 표시 32회, 처리량 24회, 분류 자료 4회, 키보드 29회를 확인한다. 커밋 직전 동일 코드의 [브라우저 시험](metrics.jsonl)은 PASS, 네트워크 외부 요청과 브라우저 오류 0건. 단일 HTML 63509바이트, SHA-256 `4ac3d4e295dda810ac2e10f2c5b8515a09d94763d885a9a0faee6fe4cd8b3062`. 문제가 있으면 같은 소스에서 `evidence_report.py`로 새 파일을 만들고 `--verify`로 대조한다. 외부 독립 검증과 실서비스 검증 NOT_RUN.
