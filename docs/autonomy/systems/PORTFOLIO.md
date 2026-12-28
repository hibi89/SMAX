# SMAX² 시스템 설계와 실측

소규모 사업장이 정산 예외를 위임했다가 정지하거나 증빙을 수정해도 마지막으로 승인된 결과를 추적할 수 있도록 설계했다. Windows 한 대에서 합성 자료로 검증한 개발판이다.

```mermaid
flowchart LR
    A[Studio · 예약 실행기] --> B[SYS-03 세션과 위임 검사]
    B --> C[SYS-02 SQLite 점유]
    C --> D[잠금 밖 계산과 검산]
    D --> E[소유자·세대·시각·입력 재검사]
    E -->|유효| F[검토본과 사건 동시 확정]
    E -->|무효| G[중단·재시도·격리]
    F --> H[SYS-04 결정함과 마감]
    G --> H
    I[SYS-01 장애 재현] -.-> C
    J[SYS-05 후보 평가와 복귀] -.-> B
    K[SYS-06 팀과 예산] -.-> D
    L[SYS-07 비용과 성능 계측] -.-> E
```

## 실행 중인 검산을 멈출 수 있는가

기존 실행기는 계산 중 쓰기 잠금을 유지했다. 계산을 최대 200ms 늦추고 다른 연결에서 대기 없이 쓰기를 요청하면 40회 모두 SQLITE_BUSY였다. 점유와 확정을 짧은 쓰기로 나누고 그 사이에 계산하도록 바꾸자 같은 조건의 40회에서 실패가 없었다. 정지를 먼저 요청했는데도 결과가 남은 사례 역시 40건에서 0건으로 줄었다.

[5차 ABBA 원시 자료와 복구 절차](evidence/9b9eb84b5c4bab6c668bed73623ef776c31643f9/summary.md)에서 예약 정지 중앙값은 273.93→12.93ms, 수동 정지는 276.88→12.01ms였다. 일반 단건 중앙값은 각각 1.32ms와 1.61ms 늘었다. 실제 서비스 처리량으로 일반화할 수 없다.

## 로컬에서 확인하기

저장소 루트의 PowerShell에서 실행한다. 새 출력 경로를 사용한다. 보고서에는 Python 표준 라이브러리만 필요하다.

```powershell
python -I -S -B -X utf8 research/check_systems.py
python -I -S -B -X utf8 research/evidence_report.py ../review.html
python -I -S -B -X utf8 research/evidence_report.py ../review.html --verify
python -B -X utf8 autonomy/bundle.py ../studio-review
```

review.html에서 정지 시간과 일반 실행 시간, 병렬 처리, 복구, 모델 채택 판단을 확인한다. studio-review 아래 SMAX-Studio.zip을 새 폴더에 풀고 START.cmd를 실행하면 합성 실습을 시작할 수 있다. 설치본 START.md에는 다른 PC 복원 절차가 있다.

### 장애 재현

```powershell
git worktree add --detach ../smax-old aec8afb9814e3e6b3ad34d2524ebe02d3177f95a
python -B autonomy/compare_runtime.py --baseline ../smax-old --out ../locks-new.jsonl --repeat 10
python -B autonomy/probe_upgrade.py --baseline ../smax-old
python -B autonomy/probe_clock.py --include-original
```

별도 작업 트리와 합성 사본에서만 재생한다. 시계 역행 경고가 뜨면 새 검산을 중지하고 PC 날짜·시각을 확인한다. 기존 검토본을 열어 마지막 정상 상태를 대조한 뒤 다시 실행한다. 손상 사본은 격리하며 복원 뒤 기존 위임과 예약은 승계하지 않는다.

## 채택하지 않은 선택

- [팀 비교](evidence/6ee56ee51757aee6de5fd2a27b3d450008f8bbcb/summary.md)에서 재계획은 고정 팀 대비 호출을 984회에서 852회로 줄였다. 단독 방식이 가장 빨랐고 검토 대기 건수가 같아 기본값은 유지했다.
- [기기 실험](evidence/8a98936a3806dcecdb2303eb2352798075e7757f/summary.md)에서 로컬 모델은 회귀 자료 40개를 모두 맞혔지만 별도 64개에서 위험 2건을 놓쳐 자동 적용을 보류했다.
- [부하 시험](evidence/f22278a24090f541e8b83c8a6f89a353f7546934/summary.md)은 논리 직원 수와 동시 실행 수를 나눠 측정했다. 장치별 성능 차이를 고려해 기본 슬롯 1개를 유지했다.

## 역할과 검증 범위

프로젝트 소유자는 제품 목표와 비용·배포 범위를 정했다. AI 개발 도구가 설계 구체화, 코드 변경, 반례 작성, 측정 및 문서화를 수행했다. [기계 검증](evidence/40c70d03757ac3896bee7493970844d4078ea2e3/summary.md)과 [44개 항목별 근거](../../../research/acceptance_cases.json)를 연결했다. 별도 검수자에 의한 미공개 자료 평가와 실제 고객 운영은 실시하지 않았다.
