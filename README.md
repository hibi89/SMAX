# 폰 노이만 · AXI 입고 정산 비교

[SMAX² 연구실](https://smax-square.pages.dev/axi) · [실패 포함 전체 실행](https://github.com/hibi89/SMAX/actions/workflows/axi-lab.yml) · [고정한 연구 설계](https://github.com/hibi89/AXI/blob/2db2e91c1efa49322db804f47489ea89fb44343c/docs/FIRST_MISSION.md)

**32 / 32회차** · 성공 기록만 집계한다. 예정한 입력을 모두 처리했다. 다음 연구 후보는 같은 절차를 다른 열 구조에 옮겨 최초 설정 비용까지 비교하는 것이다.

- 두 경로의 결과 1536건이 기대값과 일치했다. 정상 1158건, 충돌로 인한 업무상 보류 378건이다.
- 적용 조건이 다른 파일 64건에서는 새 결과가 만들어지지 않았다. 원장에 FAILED 64건, HOLD 0건으로 남았다. 사용자에게 보여 줄 오류 구분은 별도 검토가 필요하다.
- 저장 절차의 실행 시간 중간값이 더 짧은 회차 1개, 긴 회차 31개, 반올림 후 동률 0개다.
- 두 경로 모두 모델을 호출하지 않았다. 단순 계산에서는 기존 자동 경로도 이미 규칙으로 처리하므로 모델 호출 절감 효과를 측정할 수 없다.

## 해석 범위

공개 입력과 합성 변형만 사용했다. 8개 입력 × 3가지 형태 × 2개 경로이며, 반복 행이나 빈 자료로 인해 독립 표본 수는 더 적다. 최초 준비와 승격 비용은 제외했다. 순서가 고정되고 실행기 환경이 달라질 수 있어 일반적인 성능 우열을 결론 내리지 않는다. 소스판 실험이며 배포 ZIP, 모델, 실기기, 프로젝트 자동 수정은 검증하지 않았다.

## 회차별 근거

회차 | 실험 | 충돌 보류 / 48 | 자동 중앙값 ms | 저장 중앙값 ms | 기록
---|---|---:|---:|---:|---
[32](round-32.json) | 499행 / 순서 혼합 | 0 | 8.431 | 12.990 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[31](round-31.json) | 499행 / 양·음 한계 | 0 | 6.122 | 9.071 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[30](round-30.json) | 499행 / 동일 키 충돌 | 48 | 9.544 | 14.814 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[29](round-29.json) | 499행 / 거래처 변경·금액 차이 | 24 | 9.881 | 15.095 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[28](round-28.json) | 499행 / 거래처 변경·같은 금액 | 0 | 9.458 | 14.559 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[27](round-27.json) | 499행 / 모두 중복 | 0 | 9.290 | 14.750 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[26](round-26.json) | 200행 / 순서 혼합 | 0 | 4.952 | 8.776 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[25](round-25.json) | 200행 / 양·음 한계 | 0 | 4.498 | 8.885 | [실행](https://github.com/hibi89/SMAX/actions/runs/52179047370)
[24](round-24.json) | 200행 / 동일 키 충돌 | 48 | 5.234 | 9.220 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[23](round-23.json) | 200행 / 거래처 변경·금액 차이 | 24 | 6.997 | 12.243 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[22](round-22.json) | 200행 / 거래처 변경·같은 금액 | 0 | 13.039 | 13.289 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[21](round-21.json) | 200행 / 모두 중복 | 0 | 5.643 | 9.852 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[20](round-20.json) | 64행 / 순서 혼합 | 0 | 4.082 | 8.624 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[19](round-19.json) | 64행 / 양·음 한계 | 0 | 4.446 | 8.649 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[18](round-18.json) | 64행 / 동일 키 충돌 | 48 | 5.290 | 10.318 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[17](round-17.json) | 64행 / 거래처 변경·금액 차이 | 24 | 4.762 | 9.490 | [실행](https://github.com/hibi89/SMAX/actions/runs/52148972834)
[16](round-16.json) | 64행 / 거래처 변경·같은 금액 | 0 | 6.230 | 11.767 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[15](round-15.json) | 64행 / 모두 중복 | 0 | 5.874 | 11.439 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[14](round-14.json) | 16행 / 순서 혼합 | 0 | 2.972 | 5.990 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[13](round-13.json) | 16행 / 양·음 한계 | 0 | 5.874 | 11.556 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[12](round-12.json) | 16행 / 동일 키 충돌 | 48 | 3.716 | 7.569 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[11](round-11.json) | 16행 / 거래처 변경·금액 차이 | 24 | 3.856 | 7.844 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[10](round-10.json) | 16행 / 거래처 변경·같은 금액 | 0 | 5.511 | 11.116 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[9](round-9.json) | 16행 / 모두 중복 | 0 | 4.660 | 9.987 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[8](round-8.json) | 4행 / 순서 혼합 | 0 | 25.554 | 10.614 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[7](round-7.json) | 4행 / 양·음 한계 | 0 | 2.790 | 5.744 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[6](round-6.json) | 4행 / 동일 키 충돌 | 48 | 4.664 | 10.519 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[5](round-5.json) | 4행 / 거래처 변경·금액 차이 | 24 | 3.977 | 7.656 | [실행](https://github.com/hibi89/SMAX/actions/runs/52107101110)
[4](round-4.json) | 4행 / 거래처 변경·같은 금액 | 0 | 3.796 | 24.749 | [실행](https://github.com/hibi89/SMAX/actions/runs/52105363864)
[3](round-3.json) | 4행 / 모두 중복 | 0 | 4.061 | 8.521 | [실행](https://github.com/hibi89/SMAX/actions/runs/52104895463)
[2](round-2.json) | 빈 입력·0·음수·한계 | 6 | 2.713 | 6.042 | [실행](https://github.com/hibi89/SMAX/actions/runs/52104763195)
[1](round-1.json) | 공개 8개 | 12 | 3.916 | 8.107 | [실행](https://github.com/hibi89/SMAX/actions/runs/52104686159)
