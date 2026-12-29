# 노트북 실험 결과의 GitHub 자동 동기화 설계

2026-12-29 KST · 설계판 1 · **현재 공개 전송 OFF** · [최종설계도](FINAL_BLUEPRINT.md) · [추적표](TRACKER.md) · [작업 목록](tracking/work.json)

목표는 노트북에서 검증을 마친 회차가 네트워크 복구 뒤 GitHub에서 한 번만 보이는 것이다. 실행기는 인터넷과 무관하게 계속할 수 있어야 한다. 공개 기록을 못 읽었다고 연구를 다시 돌리거나 정답을 다시 뽑지 않는다.

## 1. 무엇을 어디까지 보낼 것인가

| 대상 | 정한 위치와 소유권 |
|---|---|
| 설계·소스·개발 상태 | `hibi89/SMAX`의 `research/cima-local-v1` 브랜치 아래 `research/cima/`. 이 문서가 있는 곳이다. 수집기는 이 브랜치에 쓰지 않는다 |
| 실험 원본 | `%LOCALAPPDATA%\SMAX-CIMA\lab-v1`의 `runs.sqlite`와 회차별 내보내기. v1만 기록 권한을 갖는다 |
| 동기화 상태 | 신설할 `%LOCALAPPDATA%\SMAX-CIMA\sync-v1`의 `outbox.sqlite`, 정책, 비식별 오류 코드. 연구 원장·ZIP·작업 트리와 분리한다 |
| 공개 집계 후보 | 같은 **공개** 저장소의 전용 `research/cima-results-v1` 브랜치. 아직 만들지 않았다. 다른 브랜치로 자동 대체하지 않는다 |
| 공개 자료 | `ledger/v1/C001/cpu/w01.json`, `ledger/v1/C001/ollama/w01.json`처럼 한 회차 한 파일. `ledger/v1/INDEX.md`와 `INDEX.json`은 검증한 파일에서 재생성하는 목차 |
| 동기화 제외 | 원문·시드·정답·입력·모델 이름과 응답·추론 내용·환경·노트·경로·오류문·사용자 식별자·문헌 원문·토큰·로그·DB·ZIP·HTML·인증 정보. `summary.json`과 `PACK.cmd` 산출물도 통째로 전송 금지 |

**구현 경계**　현재 [track.py](tracking/track.py)는 수동 로컬 검산용이고 [contract.py](tracking/contract.py)는 전송할 수 있는 구조와 두 바이트열의 비교를 정의한다. 아래 발송함, 원격 어댑터, 로그인 시 기동, 승인 화면과 목차는 SYNC-01~04 개발 사양이다. `START.cmd`, `ENABLE_LOGIN.cmd`, `PAPERS_ON.cmd`는 공개 동의가 아니다.

한 번 승인한 범위 안에서는 매 회차 묻지 않는다. 첫 설정 화면에 소유자·저장소 ID·공개 여부·브랜치·계정 표시·경로·실제 JSON 예시·열 이름·적용 회차·중단 방법을 표시한다. 공개 시 완료 월, 커밋 시각·Git 작성자 정보, 실행 빈도와 성과가 추론될 수 있고 이미 복제된 내역은 회수가 어렵다. 동의하지 않으면 로컬 검산만 유지한다. 비공개 목적지로 바꾸려면 별도 승인한 저장소 ID로 새 정책을 만든다.

- 승인 객체에는 `repo_id, full_name, visibility, branch, allowed_prefixes, schema_hash, core_hash, cohort, lanes, first_wave_by_lane, allowed_until_wave, policy_version, consent_epoch, enabled`를 고정한다. 계정·대상·권한·노출 범위 또는 스키마가 바뀌면 발송을 일시 정지한다.
- 기본 시작점은 승인 직전까지 끝난 회차의 다음 번호다. 승인 이전 완료분은 미리보기 후 명시적으로 선택한 범위만 소급한다. `C000` 가속·테스트·모형 대역·기기 미확인 실험은 승인 대상으로 쓰지 않는다. 사용자 계정 한 곳과 실험 원장 한 개에 코호트 한 개를 배정한다. 동일 복제본을 여러 기기에서 쓰지 않는다.
- 새 코드, 다른 가중치·가족, 두 번째 노트북, 새 평가 계약은 코호트를 나눈다. 번호 `C001`~`C999`는 공개용 순번이다. 하드웨어 ID를 유추할 수 있는 값은 금지한다. 번호는 원격 등록 충돌 검사 후 할당하며 고갈 시 새 규격으로 옮긴다.
- 후속 R02, CIMA-08의 가상 경로와 새 지표, 손글씨, 개인 판단, v2 그래프·메타 탐색은 v1 JSON에 끼워 넣지 않는다. SYNC-04에서 별도 계약과 동의를 받아야 한다.

## 2. 완료라고 판단하는 순간

`engine.run`이 `finish`를 남긴 뒤 `report.publish`가 재채점과 파일 작성을 한다. 완료 이벤트와 완성 파일이 잠시 다를 수 있다. `lab.housekeeping`은 누락 자료를 복구할 수 있다. 관찰기는 원본을 고치지 않는다.

```mermaid
flowchart TD
  A["시작·정기 스캔"] --> B{"finish와 파일 완비?"}
  B -->|아직| C["다음 스캔 대기"]
  B -->|완비| D["사슬·동결·점수 재검산"]
  D -->|불일치| E["해당 회차 격리"]
  D -->|일치| F["허용 필드로 새 JSON 생성"]
  F --> G{"승인 범위 안?"}
  G -->|아니오| H["로컬 전용"]
  G -->|예| I["발송함에 원자 저장"]
  I --> J{"원격 파일 대조"}
  J -->|동일| K["영수증 확정"]
  J -->|다름| E
  J -->|없음| L["새 커밋과 재조회"]
  L --> J
  J -->|통신 불명| C
```

1. 사용자 로그인·재개·수동 점검 때 전체 키를 훑고, 실행 중에는 15분 간격으로 저비용 스캔한다. 변경 감지는 힌트다. 가장 큰 회차 번호 하나로 진도를 확정하면 누락을 못 찾는다. CPU와 Ollama의 완료 키 집합, 보류 집합, 원격 확인 집합을 따로 대조한다.
2. 자동판은 짧은 SQLite 읽기 트랜잭션에서 `mode=ro`, `query_only`로 시작·고정·끝의 키와 이벤트 상한을 잡고 즉시 해제한다. 새 구간은 이전에 검증한 사슬 끝과 연결하고, 체크포인트 불일치·복원·주기 감사 때 전체를 다시 검산한다. 긴 재생은 일관된 SQLite 백업을 임시 로컬 폴더에 만든 뒤 그 사본에서 수행한다. 열린 WAL DB 본체만 복사하거나 `immutable=1`로 읽지 않는다. 여유 공간 부족 시 대기한다. 온라인 원장에서 장시간 읽기 잠금을 잡지 않는다.
3. 완료 회차에 `start → freeze → finish` 순서, 예상 1,200행, 선별 이전 평가 접근 없음, 예약·응답 대조, 원장 사슬, 입력 지문·판본·모델 고정, 동일 응답의 점수와 선택기 재계산을 요구한다. `manifest.json`, `freeze.json`, `metrics.json`과 원장 값을 대조하고 `checksums.json`의 필수 파일을 다시 해시한다. CPU는 손글씨 재계산도 확인한다. 심볼릭 링크·정션·경로 이탈은 거부한다. 수동판은 전수 재생이므로 정지 또는 유휴 중 사용한다.
4. 사본과 원본의 해당 회차 끝 지문·내보내기 지문을 다시 확인한다. 작성 중이면 `WAIT_FILES`, 세 번 연속 같은 불일치면 `QUARANTINE`이다. 이후 재검산이 성공하면 원인과 회복 이벤트를 쓴다. 사슬 손상은 마지막 신뢰 지점 이후 전부 동결한다. 회차만 잘못된 경우 해당 회차만 보류하고 목차에는 누락이 보이게 한다.
5. 새 객체를 만들고 정규화·검사한다. 승인 여부와 시점, 전원, 정지 신호를 큐 삽입 때와 발송 직전, ref 갱신 직전에 모두 읽는다. 이상이 생기면 그 회차의 증거를 남기고 송신이 멈춘다. 승인 없는 dry-run은 GitHub 조회·자격증명 조회·원격 객체 생성도 하지 않는다.

## 3. 공개 계약과 동일성

[실제 CPU 가속 1회차의 변환 예](tracking/pilot-example.json)는 이미 공개된 연구의 검사용 고정 예시다. `C000`은 전송기에서 차단한다. 검증 코드가 [허용 필드의 기준](tracking/contract.py)이다.

| 키 | 설명과 검사 |
|---|---|
| `schema, core, cohort, mode, lane, wave, month_kst` | `cima.wave.v1`, 동결 실행 지문, 코호트, local만 전송, cpu 또는 ollama, 1~52 정수, 끝난 한국시간 연월. 그 외 문자열은 불허 |
| `test_n, rows, reviews` | 평가 48건, 전체 1,200행, 0~3,100 검토 단계. CPU 검토 수와 Ollama 요청 기록 수는 따로 집계 |
| `valid_replies, known_tokens, unmetered_paths, measured_ms` | 오류 없고 양의 토큰 두 항목이 있는 응답, 계측한 토큰 합, 계측 누락 경로 수, 측정 구간 합. CPU 응답·토큰은 null. 중단·실패도 전체 시도 분모에서 제거하지 않는다 |
| `arms` | 사전 정의 경로별 실제 정답, 위험, 무효, 중복, 범위, 과잉 보류, 보호 후 정답, 검토 수·토큰. 경로마다 평가 48건. 선택 경로는 재생이므로 원래 12경로와 합산 금지 |
| `studies` | 01~07 및 07b 각각 `win, lose, both, neither, decision`. 네 셀 합 48, 기준·후보의 정답 합과 교차 대조. 판정은 정해 둔 열거형만 수용 |

- `(cohort, lane, wave)`가 공개 경로의 유일 키다. 재시도 시 시각을 새로 넣지 않는다. 정규 JSON은 ASCII·키 오름차순·간격 없음·불리언 수치 금지·마지막 LF 한 개로 고정한다. `sha256(bytes)`는 공개 내용의 지문이며 Git blob SHA, 커밋 SHA, 연구 원장의 끝 지문과 구분한다.
- 일반 JSON 덤프에서 금지어 몇 개를 삭제하는 방식은 금지한다. 미지 필드, 중복 키, 과도한 크기(회차 16 KiB 초과), 잘못된 숫자, 자유 문자열, 불일치한 판정은 차단한다. 원격 본문은 원래 바이트와 비교한다. 전처리로 맞는 것처럼 만들지 않는다.
- `valid_replies`는 유효한 구조를 돌려준 건수다. 정답률·실제 서버 처리 건수·GPU 실행 증거와 구분한다. 계측 누락이 있으면 총 토큰은 하한이다. 모델 판본 혼합과 계측 불명은 공개 전 검토 대기로 보낸다. 가중치·설정·구동기 판본은 원격 필드 대신 로컬 출처 대장에서 비교한다.

## 4. 발송함과 복구

별도 사용자 디렉터리에만 아래 테이블을 만든다. 연구 원장은 읽기 전용이다. WAL과 `synchronous=FULL`을 쓰며 쓰기 트랜잭션 안에서 네트워크 요청을 하지 않는다. 값은 매개변수로 바인딩한다.

```sql
CREATE TABLE outbox (
  dest TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL, body BLOB NOT NULL,
  consent_epoch INTEGER NOT NULL, state TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
  next_utc INTEGER NOT NULL, lease_until INTEGER, lease_id TEXT,
  source_tip TEXT NOT NULL, last_error_code TEXT, created_utc INTEGER NOT NULL,
  PRIMARY KEY(dest,path)
);
CREATE TABLE receipts (
  dest TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL,
  verified_commit TEXT NOT NULL, blob_sha TEXT NOT NULL, readback_utc INTEGER NOT NULL,
  PRIMARY KEY(dest,path,digest)
);
CREATE TABLE audit (
  event_id INTEGER PRIMARY KEY, at_utc INTEGER NOT NULL, dest TEXT, path TEXT,
  code TEXT NOT NULL, old_state TEXT, new_state TEXT, policy_version TEXT
);
```

`dest`는 고정한 저장소 ID·ref·스키마의 조합이다. 회차별로 별도 트랜잭션에서 `INSERT`한다. 기존 키의 지문까지 같으면 아무것도 추가하지 않는다. 다르면 충돌 사건을 쓰고 기존 본문을 보존한다. `INSERT OR REPLACE` 금지.

- 상태는 `READY → LEASED → VERIFY_REMOTE → ACK`다. 예외는 `RETRY_AT`, `HOLD_AUTH`, `HOLD_POLICY`, `CONFLICT`, `QUARANTINE`이다. 원격 네트워크가 없어도 READY까지 남긴다. 자격증명과 응답 본문은 로그에 남기지 않는다.
- 단일 사용자 잠금과 `BEGIN IMMEDIATE`로 만료된 임차를 회수한다. 한 번에 한 전송자, 같은 코호트·레인의 최대 4회차만 묶는다. 임차는 5분, 매 60초 갱신한다. 갱신 실패 시 쓰기를 멈춘다. 커밋 직전 각 키의 지문·임차 ID를 재검사한다. 과거 임차 소유자는 영수증을 바꿀 수 없다.
- 송신 도중 재부팅되면 만료 후 `VERIFY_REMOTE`부터 시작한다. 재조회 결과 이미 같은 바이트면 영수증과 ACK를 한 로컬 트랜잭션에서 확정한다. ACK된 경로가 사라졌다면 `REMOTE_REMOVED`로 정지한다. 의도적 철회 가능성이 있어 자동 복원하지 않는다.
- 매일 로컬 완료 키와 공개 대상으로 선택한 키를 대조한다. 주 1회와 복원 직후에는 공개 경로를 전수 재조회한다. 새 원격 쓰기가 없어도 목차 불일치를 찾는다. 발송함 손실 시 승인 범위와 영수증 백업을 확인한 후 로컬 원장에서 재투영하고 원격과 재대조한다. 정책이나 삭제 이력이 불명확하면 새 공개를 막는다.
- 공개 오류 정정은 원본을 무음 교체하지 않는다. `corrections/v1/`의 선행 지문·사유 코드·대체 지문을 쓰는 별도 승인 절차를 만든 후 해당 키만 목차에서 제외·대체한다. 초기 버전은 충돌 자동 해소를 지원하지 않는다. 민감 정보 노출 의심은 즉시 전송 중단·소유자 통지·자격증명 철회 검토로 처리한다.

## 5. GitHub 쓰기와 재조회

첫 개통은 SYNC-03에서만 한다. 소유자 승인 후 현재 원격의 보안 규칙·Actions·Vercel·외부 웹훅·과금 가능성을 검토한다. 저장소의 `.github/workflows/final-blueprint-gate.yml` 등 push 범위도 확인한다. 원본 브랜치의 워크플로와 제품 전체를 그대로 복제하지 않는 데이터 전용 초기 트리를 사용한다. 검증된 빈 데이터 브랜치를 준비할 수 없으면 `HOLD_POLICY`다. 자동화가 임의로 브랜치를 만들거나 보호 설정을 낮추지 않는다.

1. HTTPS로 고정 GitHub API에만 접근한다. 저장소 ID, 소유자, 공개 범위, 정확한 전체 ref, 부모 SHA, 기존 경로 모드, 잘린 트리 여부를 확인한다. 응답의 리디렉션·권한 불명·누락 ref·불완전 트리는 중지한다. 404 하나로 파일 부재를 단정하지 않는다. 목록이 잘렸으면 하위 트리를 개별 조회한다.
2. 현재 HEAD에서 요청 경로들을 확인한다. 검증한 정상 트리에 없는 신규 키만 추가한다. 이미 같은 본문인 키는 읽은 SHA로 확인하고 다른 본문은 충돌 처리한다. 이미 ACK한 기록을 포함해 대상 브랜치가 마지막 신뢰 커밋의 후손인지 확인한다.
3. 검증된 공개 집계만으로 목차를 만든다. 코호트·레인별 최초/최종 월, 완료 번호 집합, 중간 공백, 평가 분모, 8개 비교의 네 셀과 위험·비용·미계측을 표시한다. 공개되지 않은 사유·실험 수를 유추하지 않는다. 링크는 검증한 고정 경로에서 생성한다. 같은 집합이면 순서·목차 바이트가 같다. 동일하면 빈 커밋을 만들지 않는다.
4. 새 blob과 목차를 준비한다. `POST .../git/trees`의 `base_tree`는 방금 읽은 커밋의 트리 SHA다. 새 트리 전체와 기준을 비교해 승인된 새 파일 및 두 목차 외 변경·삭제·링크·실행 파일·기타 경로가 0개인지 검사한다. `POST .../git/commits`는 부모 하나를 현재 HEAD로 둔다. 계정 기본 작성자를 유지하고 메시지는 고정된 공개 키만 쓴다.
5. ref를 다시 읽어 달라졌으면 새 부모에서 대조부터 재개한다. `PATCH .../git/refs/heads/research/cima-results-v1`에 `force=false`로 갱신한다. 일반 REST ref 갱신은 기대 SHA의 원자적 일치 조건을 제공하지 않으므로 단일 기록자와 비강제 갱신, 경합 후 재구성이 모두 필요하다. 네트워크 단절 시 성공 여부를 추측하지 않는다.
6. **ACK는 새 ref에서 실제 경로를 다시 읽은 뒤에만 준다.** 도달 가능한 커밋 SHA, blob SHA, 원격 파일의 실제 SHA-256과 로컬 바이트를 대조한다. 새 HEAD가 더 앞서면 해당 파일이 그대로인지 확인한다. 목차 오류는 별도 복구 작업이다. 커밋 생성 성공·전송 응답·CI 녹색만으로 발행 완료를 세지 않는다. 공개 파일 도달과 CI·배포 판정은 각각 기록한다.

## 6. 노트북 운영과 장애 인수표

Windows 11 일반 사용자, Python 3.11 표준 라이브러리를 우선한다. `sync/` 아래에만 개발한다. 계획 명령은 `preview`, `doctor --offline`, `scan --dry-run`, `watch`, `status`, `disable`, `reconcile`이다. 아직 실행 명령이 아니다. 초기판은 매번 dry-run으로 시작한다. 명시적 설정 후에만 사용자 시작프로그램으로 별도 관찰기를 등록할 수 있다. 기존 시작 파일을 가로채지 않는다. 감시기는 STOP·PAUSE·절전·배터리 상태를 확인하고 대기한다. 종료한 감시기를 몰래 다시 켜지 않는다.

자격증명은 별도 사용자 권한의 전송 프로세스에서만 Windows 자격 증명 관리자를 통해 읽는다. 일반 프로세스 분리는 같은 사용자 계정에 대한 강한 보안 경계가 아니다. 모델에게 임의 코드·도구·네트워크를 주지 않는다. 제한된 토큰을 쓴다면 SMAX 한 저장소와 필요한 Contents 권한만 검토하고 만료·철회 일정을 둔다. Contents 쓰기 권한 자체가 결과 브랜치에 한정되지는 않는다. 별도 제약 없이 그 위험을 감수할 수 없으면 로컬 모드를 유지한다. 토큰을 채팅, 원장, 명령행, 브라우저, 평문 설정, 환경변수에 넣지 않는다. 실행기에는 인증 정보가 필요 없다.

| 시험 | 주입 조건 | 수용 결과 |
|---|---|---|
| A01 | 미동의·철회·승인 범위 변경·C000·가짜 서버 | 인터넷 0회, 자격증명 조회 0회, 로컬 연구 유지 |
| A02 | `finish` 직후 강제 종료, 파일 절반, 보고서 변조 | 전송 0건. 정상 복구·재검사 뒤 딱 한 키 |
| A03 | 경로 이탈, 중복 JSON 키, 비밀 문자열, 수치 오염 | 필드 거부·격리. 로그에 원문 없음 |
| A04 | 30일 오프라인, 불규칙 완료와 재부팅 | 01·03 먼저 확인 후 02 복구. 누락 표시 후 최종 집합 동일 |
| A05 | ref 갱신 직후 응답 유실, 발송함 기록 전 중단 | 재조회 MATCH, 새 중복 커밋 0건, 영수증 1개 |
| A06 | 두 전송자 경합, 다른 경로 동시 변경, 동일 키 다른 값 | 임차 한 명. 최신 부모로 재구성, 타인 파일 유지, 불일치는 CONFLICT |
| A07 | 401·일반 권한 403·승인 실패·저장소 전환 | 인증 또는 정책 보류. 자동 권한 높이기·우회·무한 재시도 금지 |
| A08 | 429·한도 403·일시적 5xx·시간 초과 | Retry-After 우선, 잔량 0이면 reset 이후. 보조 제한 불명은 최소 1분. 일반 일시 장애는 1·2·4·8·16·32분 후 최대 6시간까지 늘리고 양의 무작위 지연. 연속 8회 실패 시 회로 정지 및 상태 표시 |
| A09 | 409·422, 보호 규칙, 원격 강제 갱신·삭제 | 경합 확인 시 최대 3번 재구성. 유효성 오류·삭제·이력 단절 즉시 보류 |
| A10 | DB 잠금, 디스크 부족, AC 해제, 강제 절전, 시계 역행 | 큐 보존. 서명된 시간으로 오인하지 않고 임차와 전력·공간 재평가. 연구 기록에 쓰기 0건 |
| A11 | 개인 노트 포함 ZIP, 원장 외부 복원, 모델 교체 | 파일 통째 게시 0건. 원장 지문·상태 복원 확인, 코호트 및 승인 재검토 |
| A12 | ACK된 본문 삭제, 손상된 목차, 구독 만료 | 삭제 키 재게시 금지, 정상 항목으로 목차 복구 검토, 로컬 연구는 구독과 독립 |

대역 시험에서 모든 장애를 먼저 통과한다. 이후 실제 1회분은 승인된 대상에서만 검증한다. 24시간 목표는 **온라인·전원·승인·정상 권한을 모두 갖춘 누적 가동 시간**에만 적용한다. 벽시계 지연도 옆에 기록한다. 발송 성공과 연구 성공을 섞지 않는다.

## 7. 구현 근거

GitHub 공식 [Git 참조](https://docs.github.com/en/rest/git/refs), [트리](https://docs.github.com/en/rest/git/trees), [커밋](https://docs.github.com/en/rest/git/commits), [REST 사용 권고](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api), [요청 제한](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), [토큰 관리](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens), [워크플로 트리거](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows). Windows [CredReadW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw), SQLite [WAL](https://www.sqlite.org/wal.html). 재시도 횟수·관찰 주기·경고선은 연구실의 초기 설계값이다.
