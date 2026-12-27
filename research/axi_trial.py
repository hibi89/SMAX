"""Von Neumann / SMAX: bounded public AXI settlement experiments. No LLM."""
import hashlib, json, os, random, sys, tempfile, time
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path("axi-source").resolve()
PLAN = json.loads((SOURCE/"docs/settlement_cases.v1.json").read_bytes())
BASE = json.loads((SOURCE/"fixtures/settlement.json").read_bytes())
ROUND = int(sys.argv[1])
assert 1 <= ROUND <= 32 and len(PLAN["cases"]) == 8
sys.path.insert(0, str(SOURCE/"src"))
from axi import model, storage, registry, node
from axi.__main__ import automatic


def offline(event, args):
    if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
        raise AssertionError("unexpected external operation")


sys.addaudithook(offline)
model.Ollama.generate = lambda *a, **kw: sys.exit(97)
KEYS = ("receipt", "vendor_receipt")


def task(ident, key, rows):
    t = deepcopy(BASE)
    t["task_id"] = ident
    t["case"].update(identity=key, rows=[dict(zip(PLAN["columns"], row, strict=True)) for row in rows])
    return t


def oracle(rows, key):
    groups = {}
    for vendor, receipt, cents in rows:
        k = (vendor, receipt) if key == KEYS[1] else receipt
        groups.setdefault(k, set()).add(cents)
    if any(len(v) > 1 for v in groups.values()):
        return dict(status="HOLD", total_cents=None, count=None)
    return dict(status="OK", total_cents=sum(sum(v) for v in groups.values()), count=len(groups))


def samples():
    if ROUND == 1:
        for c in PLAN["cases"]:
            rows = PLAN["inputs"][c["input"]]
            assert oracle(rows, c["identity"]) == c["expected"]
            yield c["id"], c["identity"], rows, c["expected"]
        return
    # 1 boundary round then 5 sizes x 6 difference patterns
    sizes = [4, 16, 64, 200, 499]
    n = sizes[(ROUND-3)//6]
    pattern = (ROUND-3) % 6
    for i in range(8):
        key = KEYS[i % 2]
        if ROUND == 2:
            rows = [[], [["X","R",0]], [["X","R",-1]], [["X","R",10**12],["Y","R",-10**12]]][i//2]
        else:
            rng = random.Random(100*ROUND + i//2)
            rows = [["v"+str(j%3),"r"+str(j),rng.randint(-500,500)] for j in range(n)]
            v,r,a = rows[0]
            if pattern == 0:
                rows[1:] = [[v,r,a]]*(n-1)
            elif pattern == 1:
                rows[-1] = ["other",r,a]
            elif pattern == 2:
                rows[-1] = ["other",r,a+1]
            elif pattern == 3:
                rows[-1] = [v,r,a+1]
            elif pattern == 4:
                rows[0][2], rows[-1][2] = -10**12, 10**12
            else:
                for j in range(1,n,2):
                    rows[j] = rows[j-1][:]
                rng.shuffle(rows)
        yield f"T{ROUND}c{i}",key,rows,oracle(rows,key)


def execute(t, route, file):
    before = json.dumps(t,sort_keys=True)
    rid = storage.submit(t)
    start = time.perf_counter_ns()
    if route == "L1":
        events = automatic(rid)["events"]
    else:
        events = node.operate(SimpleNamespace(op="run",file=file,run_id=rid))["events"]
    ns = time.perf_counter_ns()-start
    assert events == storage.report(rid)["events"]
    metrics = events[-2]["detail"]
    assert metrics["route"] == route and metrics["model_calls"] == 0, metrics
    raw = Path(".axi/workspaces",rid,"out/result.json").read_bytes()
    out = json.loads(raw)
    sha = hashlib.sha256(raw).hexdigest()
    assert events[-1]["detail"]["artifact"] == sha
    assert events[-1]["state"] == ("HOLD" if out["status"] == "HOLD" else "COMPLETED")
    assert json.dumps(t,sort_keys=True) == before
    return out,sha,ns


work = Path.cwd()
records = {}
rejections = []
trials = list(samples())
for route in ("L1","AXNODE"):
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        files = {}
        if route == "AXNODE":
            for c in (PLAN["cases"][0],PLAN["cases"][2]):
                rid = storage.submit(task(c["id"], c["identity"], PLAN["inputs"][c["input"]]))
                assert automatic(rid)["events"][-1]["state"] == "COMPLETED"
                k = registry.extract(rid)["node"]
                registry.verify(k,1)
                registry.change(k,1,"promote","synthetic")
                files[c["identity"]] = Path(node.write_package(k,1)["file"])
        for label,key,rows,expected in trials:
            for suffix,variant in enumerate((rows,rows[::-1],rows+rows[:1])):
                name = label+"v"+str(suffix)
                t = task(name,key,variant)
                got,sha,ns = execute(t,route,files.get(key))
                assert got == expected, (name,route,got,expected)
                record = records.setdefault(name,dict(input=hashlib.sha256(json.dumps(t["case"],sort_keys=True).encode()).hexdigest(),digest=sha,rows=len(variant),status=got["status"]))
                assert record["digest"] == sha
                record[route] = ns
        # Wrong-scope packages must not materialize an output.
        if route == "AXNODE":
            for i,key in enumerate(KEYS):
                rid = storage.submit(task("wrong"+str(i),key,PLAN["inputs"]["base"]))
                try:
                    node.operate(SimpleNamespace(op="run",file=files[KEYS[1-i]],run_id=rid))
                except PermissionError:
                    pass
                except ValueError as error:
                    if str(error) != "untrusted package":
                        raise
                status = storage.report(rid)["events"][-1]["state"]
                assert status in ("FAILED", "HOLD")
                rejections.append(status)
                assert not Path(".axi/workspaces",rid,"out/result.json").exists()
        os.chdir(work)
assert len(records)==24
if ROUND == 1:
    assert records["D01v0"]["input"] != records["D07v0"]["input"]
    assert records["D01v0"]["digest"] == records["D07v0"]["digest"]
print("AXI",ROUND,"matched",len(records)*2,"wrong scope blocked 2")
print("Wrong scope ledger states:",rejections)
Path("result.json").write_text(json.dumps(dict(cases=records,rejected=rejections),separators=(",",":")))
