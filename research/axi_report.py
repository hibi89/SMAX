"""Render an evidence-based summary from the validated public experiment index."""
from pathlib import Path
import json
import re

def label(n):
    if n == 1:
        return "공개 8개"
    if n == 2:
        return "빈 입력·0·음수·한계"
    size = [4,16,64,200,499][(n-3)//6]
    case = ["모두 중복","거래처 변경·같은 금액","거래처 변경·금액 차이","동일 키 충돌","양·음 한계","순서 혼합"][(n-3)%6]
    return f"{size}행 / {case}"


def render(data):
    rows = data["rounds"]
    n = len(rows)
    assert 1 <= n <= 32 and data["source"] == "2db2e91c1efa49322db804f47489ea89fb44343c"
    for i,x in enumerate(rows,1):
        assert x["n"] == i and re.fullmatch("[0-9]+",x["run"])
        assert all(type(x[name]) in (float,int) and 0 <= x[name] <= 10**6 for name in ("L1","AXNODE"))
        assert type(x["hold"]) == int and 0 <= x["hold"] <= 48
        assert len(x["rejected"])==2 and all(v in ("FAILED","HOLD") for v in x["rejected"])
    slow = sum(x["AXNODE"] > x["L1"] for x in rows)
    fast = sum(x["AXNODE"] < x["L1"] for x in rows)
    rejected = sum(x["rejected"].count("FAILED") for x in rows)
    hold = sum(x["hold"] for x in rows)
    upcoming = "다음 비교는 "+label(n+1)+" 조건이다." if n < 32 else "예정한 입력을 모두 처리했다. 다음 연구 후보는 같은 절차를 다른 열 구조에 옮겨 최초 설정 비용까지 비교하는 것이다."
    lines = [
        "# 폰 노이만 · AXI 입고 정산 비교",
        "",
        "[SMAX² 연구실](https://smax-square.pages.dev/axi) · [실패 포함 전체 실행](https://github.com/hibi89/SMAX/actions/workflows/axi-lab.yml) · [고정한 연구 설계](https://github.com/hibi89/AXI/blob/"+data["source"]+"/docs/FIRST_MISSION.md)",
        "",
        f"**{n} / 32회차** · 성공 기록만 집계한다. {upcoming}",
        "",
        f"- 두 경로의 결과 {48*n}건이 기대값과 일치했다. 정상 {48*n-hold}건, 충돌로 인한 업무상 보류 {hold}건이다.",
        f"- 적용 조건이 다른 파일 {2*n}건에서는 새 결과가 만들어지지 않았다. 원장에 FAILED {rejected}건, HOLD {2*n-rejected}건으로 남았다. 사용자에게 보여 줄 오류 구분은 별도 검토가 필요하다.",
        f"- 저장 절차의 실행 시간 중간값이 더 짧은 회차 {fast}개, 긴 회차 {slow}개, 반올림 후 동률 {n-fast-slow}개다.",
        "- 두 경로 모두 모델을 호출하지 않았다. 단순 계산에서는 기존 자동 경로도 이미 규칙으로 처리하므로 모델 호출 절감 효과를 측정할 수 없다.",
        "",
        "## 해석 범위",
        "",
        "공개 입력과 합성 변형만 사용했다. 8개 입력 × 3가지 형태 × 2개 경로이며, 반복 행이나 빈 자료로 인해 독립 표본 수는 더 적다. 최초 준비와 승격 비용은 제외했다. 순서가 고정되고 실행기 환경이 달라질 수 있어 일반적인 성능 우열을 결론 내리지 않는다. 소스판 실험이며 배포 ZIP, 모델, 실기기, 프로젝트 자동 수정은 검증하지 않았다.",
        "",
        "## 회차별 근거",
        "",
        "회차 | 실험 | 충돌 보류 / 48 | 자동 중앙값 ms | 저장 중앙값 ms | 기록",
        "---|---|---:|---:|---:|---",
    ]
    for x in reversed(rows):
        i=x["n"]
        lines.append(f"[{i}](round-{i}.json) | {label(i)} | {x['hold']} | {x['L1']:.3f} | {x['AXNODE']:.3f} | [실행](https://github.com/hibi89/SMAX/actions/runs/{x['run']})")
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    Path("README.md").write_text(render(json.loads(Path("index.json").read_bytes())),encoding="utf8")
