# 먼저 보낸 검색의 응답이 늦게 도착할 때

2026-12-28 06:36 KST · SYS-03/04 · SQ-04/05/14 (R04/05/14) · A11/12/13/37

기준 `33d3525f7ed3f921a3c8c4085dba250fd9197da2` → 수정 `27fb0d58c39a6a23598bfccd43fcc850e02cbd63`. Windows 11, Python 3.11.9, SQLite 3.45.1, Edge 159.0.4402.78. 새 임시 회사 두 곳. 2024-01부터 34개월 동안 같은 발주번호를 매달 한 번씩 기록했다. 외부 요청과 페이지 오류 0건.

```powershell
Push-Location autonomy
python -I -B -X utf8 check_search_ui.py --prior
python -I -B -X utf8 check_search_ui.py
python -B -X utf8 -m unittest -v test_search_walk test_dashboard test_history_walk test_office test_status_limit test_studio_http test_settle_due test_supersession
python -B -X utf8 check_studio_ui.py 새폴더
Pop-Location
```

- [실제 관측](metrics.jsonl)에서 구판은 예상대로 종료 1, 수정판은 종료 0이다. 34건 중 최대 30건 → 34건 전부 열람. 가장 오래된 사건의 정산 월·RT1·I11도 대조했다.
- 화면의 ‘감액 증빙 필요’로 찾으면 0건 → 34건이다. 기존 결과에 빠졌던 정산 월과 판본을 붙였다.
- P100 검색의 정상 응답을 잠시 보류하고 일치하는 자료가 없는 검색을 먼저 끝낸 뒤, 보관한 응답을 전달했다. 늦은 응답으로 되살아난 행 30 → 0. 다른 회사 검색 결과 0건.
- 조회를 시작할 때의 사건별 로그를 고정하고 다음 페이지를 세션과 질의에 한정한다. 목록을 여는 동안 사건이 정정되면 다음 페이지는 원래 판본을 유지하고 상세 조회는 새 근거를 제시한다. 지난 판본 승인 시도는 409로 거절한다. 관련 단위 시험 45 PASS, Studio 화면 7개와 다운로드 2개 PASS.

재조회는 새 검색으로 시작한다. 별도 독립 시험, 실고객 식별·운영 적용 NOT_RUN.
