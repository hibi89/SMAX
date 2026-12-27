"""Observe only the fixed public December AXI relay. No source checkout."""
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RUN = "52107101110"
SOURCE = "25e214d268869160ae3116a05b056393dc1d769f"
AXI = "2db2e91c1efa49322db804f47489ea89fb44343c"
END = dt.datetime(2026,12,28,11,tzinfo=dt.timezone.utc)


def read(path):
    return json.loads(subprocess.check_output(["gh", "api", "repos/hibi89/SMAX/"+path],timeout=30))


def decide(run, data, now):
    if (str(run["id"])!=RUN or run["head_sha"]!=SOURCE or run["head_branch"]!="main"
        or run["path"]!=".github/workflows/axi-relay.yml" or run["event"]!="workflow_dispatch"
        or run["head_repository"]["full_name"]!="hibi89/SMAX" or data["source"]!=AXI):
        return "blocked"
    rows=data["rounds"]
    if not 5<=len(rows)<=32:
        return "blocked"
    for i,x in enumerate(rows,1):
        if x["n"]!=i or not re.fullmatch("[0-9]+",x["run"]) or not 0<=x["hold"]<=48:
            return "blocked"
    if len(rows)==32:
        return "done"
    if now>=END or run["conclusion"] in ("cancelled","skipped","action_required"):
        return "stopped"
    if run["conclusion"] in ("failure","timed_out"):
        return "retry" if run["run_attempt"]==1 else "inspect"
    if run["status"]=="completed":
        return "inspect"
    age=(now-dt.datetime.fromisoformat(rows[-1]["at"])).total_seconds()
    return "late" if age>4500 else "healthy"


def test():
    now=END-dt.timedelta(hours=5)
    run=dict(id=RUN,head_sha=SOURCE,head_branch="main",path=".github/workflows/axi-relay.yml",
             event="workflow_dispatch",head_repository=dict(full_name="hibi89/SMAX"),
             status="waiting",conclusion=None,run_attempt=1)
    data=dict(source=AXI,rounds=[dict(n=i,run=RUN,hold=0,at=now.isoformat()) for i in range(1,33)])
    part=dict(data,rounds=data["rounds"][:5])
    assert decide(run,data,now)=="done"
    assert decide(run,part,now)=="healthy"
    assert decide(run,part,now+dt.timedelta(hours=2))=="late"
    failed=dict(run,conclusion="failure",status="completed")
    assert decide(failed,part,now)=="retry"
    assert decide(dict(failed,run_attempt=2),part,now)=="inspect"
    assert decide(dict(failed,conclusion="cancelled"),part,now)=="stopped"
    assert decide(failed,part,END)=="stopped"
    assert decide(dict(failed,head_sha="other"),part,now)=="blocked"
    assert decide(failed,dict(part,rounds=part["rounds"][1:]),now)=="blocked"
    print("9 policy checks passed")


if __name__=="__main__":
    test()
    if sys.argv[1:] == ["--test"]:
        sys.exit()
    run=read("actions/runs/"+RUN)
    data=json.loads(Path("index.json").read_bytes())
    state=decide(run,data,dt.datetime.now(dt.timezone.utc))
    print("rounds",len(data["rounds"]),"relay",run["status"],"attempt",run["run_attempt"],"health",state)
    if state=="retry" and os.environ["GITHUB_EVENT_NAME"]=="workflow_run":
        print("retry=true",file=open(os.environ["GITHUB_OUTPUT"],"a"))
    elif state not in ("healthy","done","stopped"):
        raise SystemExit("Check the relay and last published round. No result was changed.")
