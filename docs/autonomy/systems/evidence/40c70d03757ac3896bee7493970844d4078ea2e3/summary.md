# 2026-12-28 10:31 KST · 개발자 재검사

기준판 `40c70d03757ac3896bee7493970844d4078ea2e3`. Windows 11, Python 3.11.9, SQLite 3.45.1, Node 24.22.3. [인수 조건](../../../ACCEPTANCE.md)과 [매핑](../../../../../research/acceptance_cases.json)을 대조했다. 새 연결 검사기는 이 274개 시험을 실행한 뒤 추가한 도구다.

- [검사 목록과 집계](suite.json)에서 autonomy 205개, research 35개, cloud 28개, core 6개가 통과했다. 로컬 임시 폴더를 사용했다. Python은 각 디렉터리에서 test_*.py 모듈을 unittest -v로 실행했다. 브라우저 전용 test_local.py는 이 집계에서 제외했다. Node는 cloud/test*.mjs 및 tests/core.test.mjs를 각각 node --test --test-reporter=tap으로 실행했다.
- [정규화한 로그](autonomy.txt)에서 인수표가 참조한 고유 메서드 157개가 모두 확인됐다. 생략, 잘못된 총수, 실패 표시를 주입한 세 가지 로그는 모두 거절됐다. 자료 36개 재계산과 오프라인 보고서 지문도 일치했다.
- 아래 명령은 인수 조건 44개의 연결과 저장한 로그를 검사한다. 별도 UI 실행이나 독립 검수 합격을 뜻하지 않는다. A09는 실제 프로세스 종료, A24는 모의 한도, A36은 가상 7일이다. A23 별도 PC 복원은 NOT_RUN이며 A37에도 이 제한이 남는다. A44의 비공개 평가와 사람 검토 시간 측정 역시 NOT_RUN이다.

```powershell
python -I -B -X utf8 research/check_acceptance.py --log docs/autonomy/systems/evidence/40c70d03757ac3896bee7493970844d4078ea2e3/autonomy.txt
```
